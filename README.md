# clap — source-grounded company research engine

> Not a scraper. Not a chatbot. A pipeline that turns a company name + website into an
> **evidence-backed intelligence brief** where *every* claim is linked to a source —
> built for automation-led outbound at ~10 companies/day.

Based on `context.txt`. The design rule that drives everything: **the AI never makes a
claim without a source trail, and conflicting numbers are flagged, never averaged.**

## What it produces

For each company, a folder under `company-intel/<slug>/`:

```
company-intel/culture-circle/
  00_source_index.csv              # every URL: type, trust, use_for, hash, fetched_at
  01_company_profile.json          # structured identity (each field sourced)
  02_business_model.md
  03_customer_sentiment.md         # themes only — sentiment is signal, not fact
  04_growth_and_financial_signals.md   # incl. ⚠ conflicting-claims table
  05_ops_pain_hypotheses.md        # grounded hypotheses, not diagnoses
  06_possible_automation_offers.md # the bridge from research to money
  07_outreach_angles.md            # humble, signal-driven cold DM + guardrails
  clean_markdown/                  # per-source clean markdown snapshots
  raw_pages/                       # raw HTML snapshots (optional)
  evidence/
    claims.jsonl                   # one source-tagged claim per line
    conflicts.json                 # contested fields with all sides + resolution
```

A worked, fully-populated example for **Culture Circle** ships in this repo.

## The pipeline

```
company -> queries -> discover -> classify -> extract -> claims -> conflicts -> outreach -> render
```

| Step | Module | Tooling |
|------|--------|---------|
| query ladder | `clap/queries.py` | deterministic templates (+ FMCG vertical) |
| source discovery | `clap/discover.py` | Tavily / Exa / NewsAPI (keys) — else seeds |
| classify URLs | `clap/classify.py` | host/path heuristics → type, trust, use_for |
| fetch + extract | `clap/extract.py` | **trafilatura** (text), **extruct** (JSON-LD/OG), **crawl4ai** (dynamic, optional), **Jina Reader** (`--jina`, recovers anti-bot-blocked pages via r.jina.ai), bs4 fallback — robots-aware, rate-limited |
| claim extraction | `clap/claims.py` | Claude (source-grounded JSON) — heuristic fallback |
| conflict detection | `clap/conflicts.py` | magnitude-aware comparison on metric fields |
| outreach | `clap/outreach.py` | signal→hypothesis rules + Claude DM draft |
| render | `clap/render.py` | writes the `00_–07_` brief tree |

The extractor uses the best-fit repos recommended in `context.txt`: `adbar/trafilatura`,
`extruct`, and optionally `unclecode/crawl4ai` + `microsoft/playwright-python`. Restricted
platforms (LinkedIn, mass Reddit, Crunchbase/Instagram scrapers) are deliberately **not**
automated — use official APIs or manual review.

## Install

```bash
pip install -r requirements.txt
# optional dynamic crawling (JS pages):
#   pip install crawl4ai playwright && crawl4ai-setup
```

## Configure (all via env, no secrets in code)

```bash
export ANTHROPIC_API_KEY=...   # LLM claim extraction + DM drafting (else offline heuristics)
export TAVILY_API_KEY=...      # or EXA_API_KEY / NEWSAPI_KEY for source discovery
export CLAP_CONTACT="you@example.com"   # advertised in the crawler User-Agent
```

Check what's available:

```bash
python -m clap doctor
```

## Run

```bash
# one company
python -m clap run "Culture Circle" https://www.culture-circle.com --country India \
    --category "luxury resale marketplace"

# a whole list (~10/day cadence)
python -m clap batch companies.csv

# JS-heavy sites via crawl4ai
python -m clap run "Acme" https://acme.example --dynamic

# recover anti-bot-blocked sources (Trustpilot, press wires, etc.) via Jina Reader
python -m clap run "Culture Circle" https://www.culture-circle.com --jina
```

### Blocked-page recovery (`--jina`)

Many high-value sources (business press, review sites, press wires) return `403`/`429`/`451`
to a direct fetch. With `--jina`, clap runs a **three-tier recovery chain** on blocked
pages, stopping at the first that returns real content:

1. **Jina Reader** ([`r.jina.ai`](https://r.jina.ai/)) — fetches + renders server-side, returns clean markdown. Keyless; set `JINA_API_KEY` for higher limits.
2. **Wayback Machine** ([`web.archive.org`](https://web.archive.org/)) — closest archived snapshot. Beats geo-blocks (`451`) and verify-walls (e.g. Trustpilot) that Jina can't. Content is as-of the snapshot date (recorded in the `engine` tag as `wayback@<timestamp>`).
3. **Headless browser** (Playwright/Chromium) — renders the **public, logged-out** page with a real browser fingerprint and runs its JS. Beats soft anti-bot / JS-render walls that `403`/`451` a plain fetch — in practice it recovers Economic Times (geo-block), Reddit *post bodies*, and Quora. It opens a **fresh, unauthenticated** context every time: no login, no cookies, no `storage_state` — only the HTML a signed-out visitor sees. Install with `pip install playwright && playwright install chromium`.

**robots policy.** Direct crawling always respects `robots.txt`. Tiers 1–2 fetch from their
*own* domains (`r.jina.ai` / `web.archive.org`); tier 3 hits the origin with a browser but
reads only the public, logged-out render — so `--jina` is a deliberate, opt-in choice to read
a public archive/snapshot/render of a robots-disallowed origin. Without `--jina`, a
robots-disallowed page is simply skipped. clap never authenticates, and **mass scraping behind
a login (e.g. via a personal account) is out of scope by design** — use the platform's
official API for that.

What it recovers in practice: paid advertorials, most JS-rendered news, archived review
pages, and public forum/review threads. What still resists: hard login-gated content and pages
with no snapshot behind an aggressive interactive challenge.

Without any API keys, `run` still works: it researches the official site (+ any
`--seeds` URLs you supply) and produces the full brief tree, with claims marked
low-confidence so you know to verify.

## Ethics & safety (enforced in code)

- `robots.txt` respected by default (`CLAP_RESPECT_ROBOTS=0` to override).
- Per-host rate limiting; hard page-budget cap (we build briefs, not encyclopedias).
- No cookies / auth headers sent; blocked pages are flagged honestly, never fabricated.
- Reviews/forums/social are used as **sentiment signals only**, never as facts.
- Press releases are auto-demoted to low trust / hypothesis use.
