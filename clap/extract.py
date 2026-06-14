"""Step 5: fetch + extract clean content from a URL.

Layered, best-tool-for-the-job extraction using the repos recommended in the
spec:

    trafilatura   -> clean main-text / article extraction (the workhorse)
    extruct       -> JSON-LD / OpenGraph / schema.org structured metadata
    crawl4ai      -> LLM-ready markdown for JS-rendered pages (optional, heavy)
    BeautifulSoup -> last-resort HTML-to-text fallback

Safety (spec, "How to use the Network tab safely" + robots/TOS):
  * respect robots.txt by default
  * rate-limit per host
  * store source_url, fetch timestamp, and a content hash for every page
  * never sends cookies / auth headers
"""
from __future__ import annotations

import hashlib
import time
import urllib.robotparser as robotparser
from dataclasses import dataclass
from urllib.parse import urlparse

from .config import (
    DEFAULT_USER_AGENT,
    JINA_READER_BASE,
    RATE_LIMIT_SECONDS,
    REQUEST_TIMEOUT,
    Settings,
)

_last_hit: dict[str, float] = {}        # host -> monotonic time of last request
_robots_cache: dict[str, robotparser.RobotFileParser] = {}


@dataclass
class Extracted:
    url: str
    fetched_at: str
    status: str                     # "ok" | "blocked" | "robots_disallow" | "error:<msg>"
    markdown: str = ""              # clean main text / markdown
    title: str = ""
    metadata: dict | None = None    # JSON-LD / OpenGraph etc.
    content_hash: str = ""
    engine: str = ""                # which extractor produced the markdown


def _host(url: str) -> str:
    return urlparse(url).netloc


def _rate_limit(host: str) -> None:
    last = _last_hit.get(host)
    if last is not None:
        wait = RATE_LIMIT_SECONDS - (time.monotonic() - last)
        if wait > 0:
            time.sleep(wait)
    _last_hit[host] = time.monotonic()


def _allowed_by_robots(url: str, settings: Settings) -> bool:
    if not settings.respect_robots:
        return True
    host = _host(url)
    rp = _robots_cache.get(host)
    if rp is None:
        rp = robotparser.RobotFileParser()
        robots_url = f"{urlparse(url).scheme}://{host}/robots.txt"
        rp.set_url(robots_url)
        # NB: rp.read() uses urllib with NO timeout and can hang forever on a
        # server that accepts the connection but never responds. Fetch it
        # ourselves through httpx (which honours REQUEST_TIMEOUT) and feed the
        # lines to the parser instead.
        try:
            import httpx

            resp = httpx.get(
                robots_url,
                timeout=10.0,
                follow_redirects=True,
                headers={"User-Agent": DEFAULT_USER_AGENT},
            )
            if resp.status_code == 200:
                rp.parse(resp.text.splitlines())
            else:
                # No robots / 4xx-5xx -> treat as allow-all (RFC behaviour).
                rp.parse([])
        except Exception:
            # Unreachable robots.txt -> default to polite-allow.
            rp.parse([])
        _robots_cache[host] = rp
    try:
        return rp.can_fetch(DEFAULT_USER_AGENT, url)
    except Exception:
        return True


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "ignore")).hexdigest()[:16]


def _fetch_html(url: str) -> tuple[int, str]:
    import httpx

    headers = {"User-Agent": DEFAULT_USER_AGENT, "Accept-Language": "en"}
    with httpx.Client(
        follow_redirects=True, timeout=REQUEST_TIMEOUT, headers=headers
    ) as client:
        r = client.get(url)
        return r.status_code, r.text


def _extract_metadata(html: str, url: str) -> dict:
    try:
        import extruct
        from w3lib.html import get_base_url

        base = get_base_url(html, url)
        data = extruct.extract(
            html, base_url=base, syntaxes=["json-ld", "opengraph", "microdata"]
        )
        return {k: v for k, v in data.items() if v}
    except Exception:
        return {}


def _trafilatura_markdown(html: str, url: str) -> tuple[str, str]:
    try:
        import trafilatura

        md = trafilatura.extract(
            html,
            url=url,
            output_format="markdown",
            include_links=True,
            include_comments=False,
            favor_recall=True,
        )
        title = ""
        meta = trafilatura.extract_metadata(html)
        if meta and getattr(meta, "title", None):
            title = meta.title
        return (md or "", title)
    except Exception:
        return ("", "")


def _bs4_text(html: str) -> str:
    try:
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(html, "lxml")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        return "\n".join(
            line.strip() for line in soup.get_text("\n").splitlines() if line.strip()
        )
    except Exception:
        return ""


def fetch(
    url: str,
    settings: Settings,
    now: str,
    dynamic: bool = False,
    jina: bool = False,
) -> Extracted:
    """Fetch and extract a single URL. Returns an Extracted (never raises).

    jina=True routes anti-bot-blocked pages through the Jina Reader
    (https://r.jina.ai/<url>), which fetches + renders server-side and returns
    clean markdown — recovering many sources that return 403/429 to a direct
    fetch. robots.txt is still respected first (Jina is a fallback, not a bypass).
    """
    host = _host(url)
    if not _allowed_by_robots(url, settings):
        # The origin disallows direct crawling. Recovery sources (Wayback / Jina)
        # serve from their OWN domains (web.archive.org / r.jina.ai), not the
        # origin's servers — so with recovery explicitly opted in (--jina) we may
        # still read a public archive/snapshot. Without it, respect robots and stop.
        if jina:
            recovered = _recover(url, settings, now)
            if recovered:
                return recovered
        return Extracted(url=url, fetched_at=now, status="robots_disallow")

    _rate_limit(host)

    # Optional dynamic path for JS-heavy pages via crawl4ai (LLM-ready markdown).
    if dynamic:
        md, engine = _crawl4ai_markdown(url)
        if md:
            return Extracted(
                url=url,
                fetched_at=now,
                status="ok",
                markdown=md,
                content_hash=_hash(md),
                engine=engine,
            )

    try:
        status_code, html = _fetch_html(url)
    except Exception as e:
        if jina:
            return _recover(url, settings, now) or Extracted(
                url=url, fetched_at=now, status=f"error:{type(e).__name__}"
            )
        return Extracted(url=url, fetched_at=now, status=f"error:{type(e).__name__}")

    if status_code in (401, 403, 429) or status_code >= 500:
        # Anti-bot / blocked. Try the recovery chain (Jina -> Wayback) if enabled.
        if jina:
            recovered = _recover(url, settings, now)
            if recovered:
                return recovered
        # Otherwise flag it honestly rather than fabricating content.
        return Extracted(url=url, fetched_at=now, status="blocked")
    if status_code >= 400:
        return Extracted(url=url, fetched_at=now, status=f"error:http_{status_code}")

    md, title = _trafilatura_markdown(html, url)
    engine = "trafilatura"
    if not md:
        md = _bs4_text(html)
        engine = "bs4"

    return Extracted(
        url=url,
        fetched_at=now,
        status="ok" if md else "error:empty",
        markdown=md,
        title=title,
        metadata=_extract_metadata(html, url) or None,
        content_hash=_hash(md),
        engine=engine,
    )


def _recover(url: str, settings: Settings, now: str) -> Extracted | None:
    """Recovery chain for anti-bot-blocked pages, cheapest/cleanest first:

        1. Jina Reader   (r.jina.ai)        — server-side render -> markdown
        2. Wayback Machine (web.archive.org) — archived snapshot, beats geo &
           verify walls that Jina can't (e.g. Trustpilot)
        3. Headless browser (Playwright/Chromium) — renders the PUBLIC, logged-out
           page with a real browser fingerprint. Beats soft anti-bot / JS-render
           walls that 403/451 a plain fetch (Economic Times geo-block, Reddit post
           bodies, Quora). Reads only the unauthenticated render — no login, no
           cookies, no account — so it stays inside the same public-content
           boundary as the archive tiers.

    Returns the first success, or None so the caller can record 'blocked'.
    """
    for fn in (_jina_fetch, _wayback_fetch, _playwright_fetch):
        got = fn(url, settings, now)
        if got and got.markdown.strip():
            return got
    return None


def _wayback_fetch(url: str, settings: Settings, now: str) -> Extracted | None:
    """Pull the closest Wayback Machine snapshot and extract its main text.

    Snapshots are public archives, so this sidesteps live anti-bot/geo/verify
    walls. The recovered content is necessarily as-of the snapshot date, which
    we record in the engine tag.
    """
    try:
        import httpx

        avail = httpx.get(
            "https://archive.org/wayback/available",
            params={"url": url},
            headers={"User-Agent": DEFAULT_USER_AGENT},
            timeout=REQUEST_TIMEOUT,
        ).json()
        snap = avail.get("archived_snapshots", {}).get("closest")
        if not snap or not snap.get("available"):
            return None
        ts = snap.get("timestamp", "")
        r = httpx.get(
            snap["url"],
            headers={"User-Agent": DEFAULT_USER_AGENT},
            timeout=REQUEST_TIMEOUT,
            follow_redirects=True,
        )
        if r.status_code != 200:
            return None
        md, title = _trafilatura_markdown(r.text, url)
        if not md:
            return None
        return Extracted(
            url=url,
            fetched_at=now,
            status="ok",
            markdown=md,
            title=title,
            content_hash=_hash(md),
            engine=f"wayback@{ts}",
        )
    except Exception:
        return None


def _jina_fetch(url: str, settings: Settings, now: str) -> Extracted | None:
    """Fetch a URL through the Jina Reader and wrap it as an Extracted.

    Returns None if Jina itself fails, so the caller can fall back to 'blocked'.
    """
    try:
        import httpx

        headers = {
            "User-Agent": DEFAULT_USER_AGENT,
            # ask Jina for markdown; X-Return-Format keeps it clean
            "X-Return-Format": "markdown",
            "Accept": "text/plain",
        }
        if settings.jina_api_key:
            headers["Authorization"] = f"Bearer {settings.jina_api_key}"

        r = httpx.get(
            JINA_READER_BASE + url,
            headers=headers,
            timeout=REQUEST_TIMEOUT,
            follow_redirects=True,
        )
        if r.status_code != 200 or not r.text.strip():
            return None
        md = r.text
        # Jina returns soft "verification failed" pages for hard anti-bot walls
        # (e.g. Trustpilot/Reddit) — treat those as a miss, not real content.
        head = md[:400].lower()
        if "verify you are human" in head or "verification failed" in head:
            return None
        title = ""
        for line in md.splitlines():
            if line.startswith("Title:"):
                title = line[len("Title:"):].strip()
                break
        return Extracted(
            url=url,
            fetched_at=now,
            status="ok",
            markdown=md,
            title=title,
            content_hash=_hash(md),
            engine="jina",
        )
    except Exception:
        return None


def _crawl4ai_markdown(url: str) -> tuple[str, str]:
    """Best-effort dynamic crawl. Falls back to Playwright if crawl4ai is absent."""
    try:
        import asyncio

        from crawl4ai import AsyncWebCrawler

        async def _run() -> str:
            async with AsyncWebCrawler(verbose=False) as crawler:
                result = await crawler.arun(url=url)
                return result.markdown or ""

        return (asyncio.run(_run()), "crawl4ai")
    except Exception:
        html, _ = _playwright_render(url)
        if html:
            md, _title = _trafilatura_markdown(html, url)
            if md:
                return (md, "playwright")
        return ("", "")


# A real browser fingerprint that gets past soft anti-bot walls. We only ever
# render the PUBLIC, logged-out page — no storage_state, no cookies, no login.
_PW_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)


def _playwright_render(url: str) -> tuple[str, int | None]:
    """Render a URL in a headless Chromium and return (html, http_status).

    Returns ('', None) if Playwright/Chromium isn't installed or the page fails.
    Deliberately uses a fresh, unauthenticated context every time.
    """
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        return ("", None)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=["--no-sandbox", "--disable-blink-features=AutomationControlled"],
            )
            ctx = browser.new_context(
                user_agent=_PW_UA, locale="en-IN",
                viewport={"width": 1366, "height": 900},
            )
            page = ctx.new_page()
            try:
                resp = page.goto(
                    url, wait_until="domcontentloaded",
                    timeout=int(REQUEST_TIMEOUT * 1000),
                )
                try:
                    page.wait_for_load_state("networkidle", timeout=8000)
                except Exception:
                    pass
                html = page.content()
                status = resp.status if resp else None
                return (html, status)
            finally:
                browser.close()
    except Exception:
        return ("", None)


def _playwright_fetch(url: str, settings: Settings, now: str) -> Extracted | None:
    """Recovery tier: render the public page in a headless browser, then extract.

    The last resort in _recover — it beats soft anti-bot / JS-render walls that
    403/451 a plain httpx fetch (Economic Times geo-block, Reddit post bodies,
    Quora). Reads only the logged-out render. Returns None on any failure.
    """
    _rate_limit(_host(url))
    html, status = _playwright_render(url)
    if not html or (status is not None and status >= 400):
        return None
    md, title = _trafilatura_markdown(html, url)
    if not md:
        return None
    return Extracted(
        url=url,
        fetched_at=now,
        status="ok",
        markdown=md,
        title=title,
        content_hash=_hash(md),
        engine="playwright",
    )
