"""Render collected claims/conflicts/outreach into the on-disk intel file tree
described in context.txt:

    company-intel/<slug>/
      00_source_index.csv
      01_company_profile.json
      02_business_model.md
      03_customer_sentiment.md
      04_growth_and_financial_signals.md
      05_ops_pain_hypotheses.md
      06_possible_automation_offers.md
      07_outreach_angles.md
      raw_pages/            (raw HTML/markdown snapshots)
      clean_markdown/       (per-source clean markdown)
      evidence/claims.jsonl
      evidence/conflicts.json
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

from .models import Claim, Conflict, Source, dumps


def _best(claims: list[Claim], field: str) -> Claim | None:
    cand = [c for c in claims if c.field == field]
    if not cand:
        return None
    order = {"high": 0, "medium": 1, "medium_low": 2, "low": 3}
    return sorted(cand, key=lambda c: order.get(c.confidence.value, 9))[0]


def write_intel(
    out_dir: Path,
    company_name: str,
    website: str,
    sources: list[Source],
    claims: list[Claim],
    conflicts: list[Conflict],
    outreach: dict,
    now: str,
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for sub in ("raw_pages", "clean_markdown", "evidence"):
        (out_dir / sub).mkdir(exist_ok=True)

    _write_source_index(out_dir / "00_source_index.csv", sources)
    _write_profile(out_dir / "01_company_profile.json", company_name, website, claims, conflicts, now)
    _write_business_model(out_dir / "02_business_model.md", claims)
    _write_sentiment(out_dir / "03_customer_sentiment.md", claims)
    _write_growth(out_dir / "04_growth_and_financial_signals.md", claims, conflicts)
    _write_ops(out_dir / "05_ops_pain_hypotheses.md", outreach)
    _write_offers(out_dir / "06_possible_automation_offers.md", outreach)
    _write_outreach(out_dir / "07_outreach_angles.md", outreach)

    # evidence
    with (out_dir / "evidence" / "claims.jsonl").open("w") as f:
        for c in claims:
            f.write(json.dumps(c.to_dict(), ensure_ascii=False) + "\n")
    (out_dir / "evidence" / "conflicts.json").write_text(
        dumps([c.to_dict() for c in conflicts])
    )


def _write_source_index(path: Path, sources: list[Source]) -> None:
    cols = ["url", "title", "source_type", "trust_level", "use_for",
            "discovered_via", "content_hash", "fetched_at"]
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for s in sources:
            w.writerow(s.to_row())


def _write_profile(path, company_name, website, claims, conflicts, now) -> None:
    fields = ["legal_name", "brand_name", "headquarters", "founders", "founding_year",
              "country", "cin", "gst", "employee_count", "business_model",
              "product_categories", "channels", "authentication_process"]
    profile = {"brand_name": company_name, "website": website, "generated_at": now}
    for fld in fields:
        c = _best(claims, fld)
        if c:
            profile[fld] = {"value": c.value, "source": c.source_url,
                            "confidence": c.confidence.value}
    profile["conflicted_fields"] = [c.field for c in conflicts]
    profile["claim_count"] = len(claims)
    path.write_text(dumps(profile))


def _md_claim_list(claims: list[Claim], fields: set[str]) -> str:
    lines = []
    for c in claims:
        if c.field in fields:
            lines.append(f"- **{c.field}**: {c.value}  \n  "
                         f"_source_: {c.source_url} · _conf_: {c.confidence.value}")
    return "\n".join(lines) or "_No claims captured for this section._"


def _write_business_model(path, claims) -> None:
    path.write_text(
        "# Business Model\n\n"
        + _md_claim_list(claims, {"business_model", "product_categories", "channels",
                                  "competitors", "tech_stack", "authentication_process"})
        + "\n"
    )


def _write_sentiment(path, claims) -> None:
    items = [c for c in claims if c.field == "customer_sentiment"]
    body = "\n".join(f"- {c.value}  \n  _source_: {c.source_url} · _conf_: {c.confidence.value}"
                     for c in items) or "_No sentiment captured._"
    path.write_text(
        "# Customer Sentiment\n\n"
        "> Sentiment is a *signal*, not a fact. Themes only; verify before quoting.\n\n"
        + body + "\n"
    )


def _write_growth(path, claims, conflicts) -> None:
    growth = _md_claim_list(claims, {"funding", "investors", "valuation", "gmv",
                                     "revenue", "monthly_active_users", "verified_sellers",
                                     "listings_count", "store_count", "store_locations",
                                     "expansion_plans", "employee_count"})
    cflines = []
    for cf in conflicts:
        vals = "; ".join(f'{c["value"]} ({c["source_type"]}, {c["source_date"]})'
                         for c in cf.claims)
        cflines.append(f"- **{cf.field}** → {vals}  \n  _resolution_: {cf.resolution}")
    cf_block = "\n".join(cflines) or "_No conflicts detected._"
    path.write_text(
        "# Growth & Financial Signals\n\n" + growth +
        "\n\n## ⚠ Conflicting claims (verify on call)\n\n" + cf_block + "\n"
    )


def _write_ops(path, outreach) -> None:
    lines = ["# Operational Pain Hypotheses\n",
             "> Hypotheses, not facts. Each is grounded in an observed public signal.\n"]
    for h in outreach.get("ops_pain_hypotheses", []):
        lines.append(f"- **{h.get('hypothesis','')}**")
        if h.get("grounded_in"):
            lines.append(f"  - grounded in: {', '.join(h['grounded_in'])}")
        if h.get("why_it_hurts_at_scale"):
            lines.append(f"  - why at scale: {h['why_it_hurts_at_scale']}")
    path.write_text("\n".join(lines) + "\n")


def _write_offers(path, outreach) -> None:
    offer = outreach.get("automation_offer", {})
    steps = "\n".join(f"  {i+1}. {s}" for i, s in enumerate(offer.get("workflow_steps", [])))
    path.write_text(
        "# Possible Automation Offers\n\n"
        f"## {offer.get('name','(unnamed offer)')}\n\n"
        f"**Outcome:** {offer.get('outcome','')}\n\n"
        f"**Workflow:**\n{steps}\n"
    )


def _write_outreach(path, outreach) -> None:
    dm = outreach.get("outreach_dm", "")
    note = outreach.get("_note", "")
    path.write_text(
        "# Outreach Angles\n\n"
        "## Cold DM (draft — review before sending)\n\n"
        f"> {dm}\n\n"
        + (f"_Note: {note}_\n" if note else "")
    )
