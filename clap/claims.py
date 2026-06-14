"""Step 6: normalise extracted page content into source-grounded Claims.

The cardinal rule from the spec: *do not let the LLM write the company profile
directly.* It extracts atomic, typed claims, each carrying the source_url it came
from. We process one source at a time so the model physically cannot attribute a
fact to a page it didn't see.

Without ANTHROPIC_API_KEY this module degrades to a regex/keyword miner that pulls
a handful of high-signal claims (founders, funding figures, metrics) so the
pipeline still produces *something* — clearly marked low-confidence.
"""
from __future__ import annotations

import json
import re

from .config import LLM_MODEL, Settings
from .extract import Extracted
from .models import Claim, Confidence, SourceType

# Canonical fields we try to fill (maps onto the data-brick schema in the spec).
TARGET_FIELDS = [
    "legal_name", "brand_name", "website", "headquarters", "founders",
    "founding_year", "country", "business_model", "product_categories",
    "channels", "funding", "investors", "valuation", "gmv", "revenue",
    "monthly_active_users", "verified_sellers", "listings_count", "store_count",
    "store_locations", "expansion_plans", "employee_count", "cin", "gst",
    "tech_stack", "authentication_process", "competitors", "customer_sentiment",
    "operational_signal",
]

_SYSTEM = """You are a precise company-research analyst. You extract ATOMIC FACTUAL CLAIMS from ONE web page.

Hard rules:
- Only extract claims actually supported by the provided text. Never invent or infer beyond it.
- Each claim must map to one of these fields when possible: {fields}. If none fits, use a short snake_case field name.
- A claim is one fact. "Founded by A and B in 2023" -> two claims (founders, founding_year) OR one founders claim with value "A and B"; prefer the smallest faithful unit.
- Set confidence based on the source_type you are told about and the language:
    high       = official site / registry stating a hard fact
    medium     = independent reporting (news)
    medium_low = single press release / company-authored marketing / vague claim
    low        = forum/social opinion, unverified
- For reviews/forums/app stores: do NOT extract numbers as facts. Instead emit field "customer_sentiment" with a value summarising the theme.
- Always include a short "reason" explaining the confidence.

Return ONLY a JSON object: {{"claims": [{{"field","value","confidence","reason"}}]}}. No prose."""


def extract_claims(
    page: Extracted,
    source_type: SourceType,
    settings: Settings,
    now: str,
) -> list[Claim]:
    if page.status != "ok" or not page.markdown.strip():
        return []

    if settings.anthropic_api_key:
        raw = _llm_claims(page, source_type, settings)
    else:
        raw = _heuristic_claims(page, source_type)

    claims: list[Claim] = []
    for item in raw:
        field = str(item.get("field", "")).strip()
        value = str(item.get("value", "")).strip()
        if not field or not value:
            continue
        try:
            conf = Confidence(item.get("confidence", "medium_low"))
        except ValueError:
            conf = Confidence.MEDIUM_LOW
        claims.append(
            Claim(
                field=field,
                value=value,
                source_url=page.url,
                source_type=source_type,
                extracted_at=now,
                confidence=conf,
                reason=str(item.get("reason", "")),
            )
        )
    return claims


def _llm_claims(page: Extracted, source_type: SourceType, settings: Settings) -> list[dict]:
    try:
        import anthropic

        client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        content = page.markdown[:18000]
        user = (
            f"source_url: {page.url}\n"
            f"source_type: {source_type.value}\n"
            f"page_title: {page.title}\n\n"
            f"PAGE TEXT:\n{content}"
        )
        msg = client.messages.create(
            model=LLM_MODEL,
            max_tokens=2000,
            system=_SYSTEM.format(fields=", ".join(TARGET_FIELDS)),
            messages=[{"role": "user", "content": user}],
        )
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        text = text[text.find("{") : text.rfind("}") + 1]
        return json.loads(text).get("claims", [])
    except Exception:
        return []


# ── offline fallback: cheap, honest, low-confidence keyword miner ──────────────
_YEAR = re.compile(r"\b(20[12]\d)\b")
_MONEY = re.compile(r"(₹|Rs\.?|INR|\$)\s?\d[\d,]*(?:\.\d+)?\s?(crore|cr|lakh|million|billion|mn|bn)?", re.I)
_MAU = re.compile(r"([\d.,]+\s?(?:million|mn|m|lakh|crore))\+?\s+(?:monthly active users|monthly users|MAU)", re.I)
_SELLERS = re.compile(r"([\d.,]+)\+?\s+(?:KYC[- ]?verified )?(?:verified )?sellers", re.I)


def _heuristic_claims(page: Extracted, source_type: SourceType) -> list[dict]:
    text = page.markdown
    out: list[dict] = []
    sentiment_source = source_type in (
        SourceType.REVIEW, SourceType.FORUM, SourceType.SOCIAL, SourceType.APP_STORE
    )

    if sentiment_source:
        snippet = " ".join(text.split())[:300]
        if snippet:
            out.append({
                "field": "customer_sentiment",
                "value": f"(unverified theme) {snippet}",
                "confidence": "low",
                "reason": "offline heuristic on a sentiment source",
            })
        return out

    for rx, field in ((_MAU, "monthly_active_users"), (_SELLERS, "verified_sellers")):
        m = rx.search(text)
        if m:
            out.append({
                "field": field, "value": m.group(0).strip(),
                "confidence": "medium_low",
                "reason": "offline regex match — verify",
            })
    money = _MONEY.search(text)
    if money:
        out.append({
            "field": "funding", "value": money.group(0).strip(),
            "confidence": "low",
            "reason": "offline regex caught a money figure; field uncertain",
        })
    year = _YEAR.search(text)
    if year and source_type in (SourceType.OFFICIAL_SITE, SourceType.REGISTRY, SourceType.NEWS):
        out.append({
            "field": "founding_year", "value": year.group(1),
            "confidence": "low", "reason": "offline regex — earliest year on page",
        })
    return out
