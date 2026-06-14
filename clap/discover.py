"""Step 3: source discovery — find candidate URLs before crawling anything.

Providers, in order of preference:
    Tavily   (TAVILY_API_KEY)   — real-time AI search
    Exa      (EXA_API_KEY)      — search engine for AIs, returns citations
    NewsAPI  (NEWSAPI_KEY)      — news monitoring

If no provider key is set, `seed_discover` returns the official site plus any
URLs you place in a `seeds.txt` next to the company input, so the rest of the
pipeline still runs. (You can also pipe URLs collected manually / via an agent.)
"""
from __future__ import annotations

from .config import Settings
from .models import CompanyInput, Source


def discover(
    company: CompanyInput,
    queries: list[str],
    settings: Settings,
    seeds: list[str] | None = None,
    max_results: int = 50,
) -> list[Source]:
    found: dict[str, Source] = {}

    def add(url: str, title: str, via: str, snippet: str = "") -> None:
        url = url.split("#")[0].rstrip("/")
        if url and url not in found:
            found[url] = Source(url=url, title=title, discovered_via=via, snippet=snippet)

    # Always seed with the official site.
    add(company.website, f"{company.company_name} — official site", "seed:official")
    for s in seeds or []:
        add(s, "", "seed:manual")

    if settings.tavily_api_key:
        for q in queries:
            for url, title, snip in _tavily(q, settings.tavily_api_key):
                add(url, title, f"tavily:{q}", snip)
    elif settings.exa_api_key:
        for q in queries:
            for url, title, snip in _exa(q, settings.exa_api_key):
                add(url, title, f"exa:{q}", snip)

    if settings.newsapi_key:
        for url, title, snip in _newsapi(company.company_name, settings.newsapi_key):
            add(url, title, "newsapi", snip)

    return list(found.values())[:max_results]


def _tavily(query: str, key: str) -> list[tuple[str, str, str]]:
    try:
        import httpx

        r = httpx.post(
            "https://api.tavily.com/search",
            json={"api_key": key, "query": query, "max_results": 5},
            timeout=30,
        )
        r.raise_for_status()
        return [
            (it["url"], it.get("title", ""), it.get("content", "")[:300])
            for it in r.json().get("results", [])
        ]
    except Exception:
        return []


def _exa(query: str, key: str) -> list[tuple[str, str, str]]:
    try:
        import httpx

        r = httpx.post(
            "https://api.exa.ai/search",
            headers={"x-api-key": key},
            json={"query": query, "numResults": 5, "type": "auto"},
            timeout=30,
        )
        r.raise_for_status()
        return [
            (it["url"], it.get("title", ""), (it.get("text") or "")[:300])
            for it in r.json().get("results", [])
        ]
    except Exception:
        return []


def _newsapi(company_name: str, key: str) -> list[tuple[str, str, str]]:
    try:
        import httpx

        r = httpx.get(
            "https://newsapi.org/v2/everything",
            params={"q": f'"{company_name}"', "sortBy": "publishedAt", "pageSize": 15},
            headers={"X-Api-Key": key},
            timeout=30,
        )
        r.raise_for_status()
        return [
            (a["url"], a.get("title", ""), a.get("description", "") or "")
            for a in r.json().get("articles", [])
        ]
    except Exception:
        return []
