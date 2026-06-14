"""Step 7: conflict detection.

The single most important guardrail in the spec: do NOT collapse disagreeing
claims into one confident number. When two sources give different values for the
same field, surface BOTH with their dates/sources and mark them
`verify_on_call`.

We only flag conflicts on fields where a disagreement is meaningful (metrics,
valuation, counts). Free-text fields like customer_sentiment are expected to vary.
"""
from __future__ import annotations

import re

from .models import Claim, Conflict

# Fields where divergent values are genuine conflicts worth flagging.
CONFLICTABLE = {
    "monthly_active_users", "verified_sellers", "listings_count", "store_count",
    "gmv", "revenue", "valuation", "funding", "employee_count", "founding_year",
}

# Require at least one digit — a bare '.' (e.g. from 'Pvt. Ltd.') is not a number.
_NUM = re.compile(r"\d[\d.]*")
_SCALE = {"lakh": 1e5, "million": 1e6, "mn": 1e6, "m": 1e6,
          "crore": 1e7, "cr": 1e7, "billion": 1e9, "bn": 1e9}


def _magnitude(value: str) -> float | None:
    """Rough numeric magnitude so '1M' and '5 million' are comparable."""
    v = value.lower()
    m = _NUM.search(v.replace(",", ""))
    if not m:
        return None
    num = float(m.group(0))
    for word, mult in _SCALE.items():
        if word in v:
            return num * mult
    return num


def detect(claims: list[Claim]) -> tuple[list[Conflict], set[int]]:
    """Returns (conflicts, indices_of_claims_in_conflict)."""
    by_field: dict[str, list[tuple[int, Claim]]] = {}
    for i, c in enumerate(claims):
        if c.field in CONFLICTABLE:
            by_field.setdefault(c.field, []).append((i, c))

    conflicts: list[Conflict] = []
    in_conflict: set[int] = set()

    for field, items in by_field.items():
        mags = [(_magnitude(c.value), i, c) for i, c in items]
        distinct = {round(m, 2) for m, _, _ in mags if m is not None}
        # treat as conflict if >1 materially different magnitude OR >1 distinct text
        distinct_text = {c.value.strip().lower() for _, c in items}
        if len(distinct) > 1 or (len(distinct) == 0 and len(distinct_text) > 1):
            conflict = Conflict(
                field=field,
                claims=[
                    {
                        "value": c.value,
                        "source": c.source_url,
                        "source_type": c.source_type.value,
                        "source_date": c.extracted_at,
                        "confidence": c.confidence.value,
                    }
                    for _, c in items
                ],
                resolution="conflicting_claims_verify_on_call",
            )
            conflicts.append(conflict)
            for _, i, _ in mags:
                in_conflict.add(i)
            for i, _ in items:
                in_conflict.add(i)

    return conflicts, in_conflict
