"""clap CLI.

    python -m clap run "Culture Circle" https://www.culture-circle.com --country India
    python -m clap batch companies.csv
    python -m clap doctor          # show which capabilities are available

Run `python -m clap batch companies.csv` to research a whole list (the spec's
~10 companies/day cadence).
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

from rich.console import Console

from .config import Settings
from .models import CompanyInput, today
from .pipeline import run

console = Console()
OUT_ROOT = Path("company-intel")


def _load_seeds(path: str | None) -> list[str]:
    if not path:
        return []
    p = Path(path)
    if not p.exists():
        return []
    return [ln.strip() for ln in p.read_text().splitlines() if ln.strip() and not ln.startswith("#")]


def cmd_run(args) -> int:
    settings = Settings.from_env()
    company = CompanyInput(args.name, args.website, args.country, args.category)
    run(company, settings, OUT_ROOT, seeds=_load_seeds(args.seeds),
        now=args.date or today(), dynamic=args.dynamic, jina=args.jina)
    return 0


def cmd_batch(args) -> int:
    settings = Settings.from_env()
    rows = list(csv.DictReader(Path(args.csv).open()))
    console.print(f"[bold]Researching {len(rows)} companies[/]\n")
    for row in rows:
        company = CompanyInput(
            company_name=row["company_name"],
            website=row["website"],
            country=row.get("country", ""),
            category=row.get("category", ""),
        )
        run(company, settings, OUT_ROOT, now=args.date or today(),
            dynamic=args.dynamic, jina=args.jina)
    return 0


def cmd_doctor(args) -> int:
    s = Settings.from_env()
    console.print("[bold]clap doctor[/] — capability check\n")
    def line(name, ok, hint=""):
        mark = "[green]✓[/]" if ok else "[red]✗[/]"
        console.print(f"  {mark} {name}" + (f"  [dim]{hint}[/]" if hint and not ok else ""))

    line("ANTHROPIC_API_KEY (LLM claim extraction)", bool(s.anthropic_api_key),
         "export ANTHROPIC_API_KEY=... — else offline heuristic fallback")
    line("discovery provider (Tavily/Exa/NewsAPI)", s.has_discovery_provider,
         "set TAVILY_API_KEY/EXA_API_KEY — else seeds + official site only")
    line("Blocked-page recovery (--jina: Jina + Wayback + headless browser)", True,
         "works keyless; set JINA_API_KEY for higher rate limits")
    for mod, label in [("trafilatura", "trafilatura (text extraction)"),
                       ("extruct", "extruct (structured metadata)"),
                       ("httpx", "httpx (fetching)"),
                       ("playwright", "playwright (headless-browser recovery)"),
                       ("crawl4ai", "crawl4ai (dynamic, optional)"),
                       ("anthropic", "anthropic SDK")]:
        try:
            __import__(mod)
            line(label, True)
        except Exception:
            line(label, False, f"pip install {mod}")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="clap", description="source-grounded company research engine")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="research one company")
    r.add_argument("name")
    r.add_argument("website")
    r.add_argument("--country", default="")
    r.add_argument("--category", default="")
    r.add_argument("--seeds", help="file of seed URLs (one per line)")
    r.add_argument("--dynamic", action="store_true", help="use crawl4ai for JS pages")
    r.add_argument("--jina", action="store_true",
                   help="recover anti-bot-blocked pages via the Jina Reader (r.jina.ai)")
    r.add_argument("--date", help="override 'now' (YYYY-MM-DD) for reproducible runs")
    r.set_defaults(func=cmd_run)

    b = sub.add_parser("batch", help="research a CSV of companies")
    b.add_argument("csv")
    b.add_argument("--dynamic", action="store_true")
    b.add_argument("--jina", action="store_true",
                   help="recover anti-bot-blocked pages via the Jina Reader (r.jina.ai)")
    b.add_argument("--date")
    b.set_defaults(func=cmd_batch)

    d = sub.add_parser("doctor", help="show available capabilities")
    d.set_defaults(func=cmd_doctor)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
