"""Step 2 of the pipeline: generate the search-query ladder for a company.

The spec is explicit that you do NOT jump to crawling — you start with source
discovery. Good queries are what separate a useful brief from generic noise.
"""
from __future__ import annotations

from urllib.parse import urlparse

from .models import CompanyInput


def _domain(website: str) -> str:
    netloc = urlparse(website).netloc or website
    return netloc.removeprefix("www.")


# Generic ladder that works for any company.
GENERIC_TEMPLATES = [
    '"{name}" founder',
    '"{name}" funding',
    '"{name}" revenue GMV valuation',
    '"{name}" reviews complaints',
    '"{name}" Reddit',
    '"{name}" app reviews',
    '"{name}" jobs operations careers',
    '"{name}" competitors alternatives',
    '"{name}" {legal_hint}',
    "site:{domain} terms",
    "site:{domain} returns refund",
    "site:{domain} shipping",
    "site:{domain} privacy",
    "site:{domain} careers",
]

# Extra ladder for distributor-heavy / FMCG verticals (per the spec's table).
FMCG_TEMPLATES = [
    '"{name}" distributors',
    '"{name}" GST',
    '"{name}" Tally Zoho SAP ERP',
    '"{name}" warehouse stockist',
    '"{name}" modern trade quick commerce',
    '"{name}" Amazon Flipkart Blinkit Zepto Instamart',
    '"{name}" supply chain hiring',
]


def build_queries(company: CompanyInput, legal_hint: str = "") -> list[str]:
    domain = _domain(company.website)
    ctx = {"name": company.company_name, "domain": domain, "legal_hint": legal_hint}
    queries = [t.format(**ctx).strip() for t in GENERIC_TEMPLATES]

    cat = company.category.lower()
    if any(k in cat for k in ("fmcg", "distributor", "cpg", "consumer goods")):
        queries += [t.format(**ctx) for t in FMCG_TEMPLATES]

    # de-dupe, preserve order
    seen: set[str] = set()
    out: list[str] = []
    for q in queries:
        if q and q not in seen:
            seen.add(q)
            out.append(q)
    return out
