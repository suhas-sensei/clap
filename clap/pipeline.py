"""The orchestrator: company in -> evidence-backed intel folder out.

    discover -> classify -> extract -> claims -> conflicts -> outreach -> render

Designed for the spec's cadence of ~10 companies/day: capped page budget,
rate-limited, every page snapshotted, every claim sourced.
"""
from __future__ import annotations

from pathlib import Path

from rich.console import Console

from . import classify as classify_mod
from . import claims as claims_mod
from . import conflicts as conflicts_mod
from . import discover as discover_mod
from . import outreach as outreach_mod
from . import queries as queries_mod
from . import render as render_mod
from .config import MAX_PAGES_PER_COMPANY, Settings
from .extract import fetch
from .models import Claim, CompanyInput, Source, UseFor, today

console = Console()


def run(
    company: CompanyInput,
    settings: Settings,
    out_root: Path,
    seeds: list[str] | None = None,
    now: str | None = None,
    dynamic: bool = False,
    jina: bool = False,
) -> Path:
    now = now or today()
    out_dir = out_root / company.slug
    log = console.print

    log(f"[bold cyan]▶ {company.company_name}[/]  ({company.website})")

    # 2. queries
    legal_hint = ""  # could be enriched from a registry pre-lookup
    qs = queries_mod.build_queries(company, legal_hint)
    log(f"  · {len(qs)} search queries")

    # 3. discover
    sources = discover_mod.discover(company, qs, settings, seeds=seeds)
    if not settings.has_discovery_provider:
        log("  [yellow]· no discovery provider key — using seeds + official site only[/]")
    log(f"  · {len(sources)} candidate sources")

    # 4. classify
    official_domain = _domain(company.website)
    sources = [classify_mod.classify(s, official_domain) for s in sources]

    # rank: facts-first, by trust, cap the page budget
    sources = _rank(sources)[:MAX_PAGES_PER_COMPANY]

    # 5. extract + 6. claims (skip pages classified ignore)
    all_claims: list[Claim] = []
    raw_dir = out_dir / "clean_markdown"
    raw_dir.mkdir(parents=True, exist_ok=True)

    for s in sources:
        if s.use_for == UseFor.IGNORE:
            continue
        page = fetch(s.url, settings, now, dynamic=dynamic, jina=jina)
        s.content_hash = page.content_hash
        s.fetched_at = page.fetched_at
        if page.status != "ok":
            log(f"    [dim]- {page.status:18}[/] {s.url}")
            continue
        _snapshot(raw_dir, s, page.markdown)
        cl = claims_mod.extract_claims(page, s.source_type, settings, now)
        all_claims.extend(cl)
        log(f"    [green]+ {len(cl):2d} claims[/] [dim]({page.engine})[/] {s.url}")

    # 7. conflicts
    conflicts, conflicted_idx = conflicts_mod.detect(all_claims)
    for i in conflicted_idx:
        all_claims[i].conflict_status = "in_conflict"
    log(f"  · {len(all_claims)} claims · {len(conflicts)} conflicts")

    # 8. outreach
    outreach = outreach_mod.generate(company.company_name, all_claims, conflicts, settings)

    # render
    render_mod.write_intel(
        out_dir, company.company_name, company.website,
        sources, all_claims, conflicts, outreach, now,
    )
    log(f"  [bold green]✓ written -> {out_dir}[/]\n")
    return out_dir


def _domain(website: str) -> str:
    from urllib.parse import urlparse
    return urlparse(website).netloc.removeprefix("www.")


def _rank(sources: list[Source]) -> list[Source]:
    use_order = {UseFor.FACTS: 0, UseFor.SENTIMENT: 1, UseFor.HYPOTHESIS: 2, UseFor.IGNORE: 9}
    trust_order = {"high": 0, "medium": 1, "low": 2}
    return sorted(
        sources,
        key=lambda s: (use_order[s.use_for], trust_order[s.trust_level.value]),
    )


def _snapshot(raw_dir: Path, source: Source, markdown: str) -> None:
    safe = (source.content_hash or "page") + ".md"
    (raw_dir / safe).write_text(
        f"<!-- source: {source.url} -->\n"
        f"<!-- type: {source.source_type.value} · trust: {source.trust_level.value} -->\n\n"
        + markdown
    )
