"""Step 8: turn grounded research into ops-pain hypotheses + an outreach angle.

This is the bridge between research and money. It is the ONE place the system is
allowed to be speculative — but it must (a) label hypotheses as hypotheses and
(b) ground them in observed signals, never invented facts. The spec's worked
example is the target tone: humble, specific, signal-driven.
"""
from __future__ import annotations

import json

from .config import LLM_MODEL, Settings
from .models import Claim, Conflict

# Signal -> operational-pain hypothesis (deterministic rules from the spec's
# "Priority 4: inferred operational signals" ladder). Used as the offline path
# and as structured hints to the LLM.
SIGNAL_RULES = [
    ("listings_count", "Large catalog → catalog normalisation & dedup problem across sellers."),
    ("verified_sellers", "Many sellers → onboarding / KYC / payout reconciliation problem."),
    ("store_count", "Physical stores + online marketplace → inventory & channel reconciliation."),
    ("store_locations", "Multi-city stores → stock visibility and order-routing complexity."),
    ("authentication_process", "Authentication promise → QA workflow, evidence tracking, exception handling."),
    ("expansion_plans", "Cross-border expansion → catalog, tax, pricing, logistics & support complexity."),
    ("channels", "App + web + stores → fragmented customer support and order-status."),
]

_SYSTEM = """You are an automation consultant writing the closing section of a company-intel brief.
You are given: (1) verified claims with sources, (2) flagged conflicts, (3) candidate ops-pain hypotheses.

Produce JSON with:
{
  "ops_pain_hypotheses": [{"hypothesis","grounded_in":["signal/source"],"why_it_hurts_at_scale"}],
  "automation_offer": {"name","workflow_steps":[...],"outcome"},
  "outreach_dm": "<=120 words, humble, specific, references real public signals, NO invented metrics, explicitly says these are hypotheses to verify on a call"
}

Rules:
- Every hypothesis must cite a signal that actually appears in the claims/conflicts.
- Never state a contested metric as fact; if you reference one, hedge it ('publicly claimed').
- The DM must NOT sound arrogant. Avoid 'We saw you have X problems.' Prefer 'I mapped a possible workflow that could get painful at scale.'
Return ONLY the JSON object."""


def generate(
    company_name: str,
    claims: list[Claim],
    conflicts: list[Conflict],
    settings: Settings,
) -> dict:
    present_fields = {c.field for c in claims}
    candidate_hyps = [desc for field, desc in SIGNAL_RULES if field in present_fields]

    if settings.anthropic_api_key:
        result = _llm_outreach(company_name, claims, conflicts, candidate_hyps, settings)
        if result:
            return result

    # Offline deterministic fallback.
    return {
        "ops_pain_hypotheses": [
            {"hypothesis": h, "grounded_in": ["observed signal"],
             "why_it_hurts_at_scale": "manual reconciliation across systems grows superlinearly"}
            for h in candidate_hyps
        ],
        "automation_offer": {
            "name": "Seller/order/authentication reconciliation sprint",
            "workflow_steps": [
                "seller inventory/listings", "customer orders", "authentication status",
                "courier status", "payment gateway settlement", "refunds/returns",
                "seller payout rules", "-> exception dashboard",
                "-> daily alerts to ops/finance/support",
            ],
            "outcome": "one daily exception report instead of scattered manual checks",
        },
        "outreach_dm": (
            f"Hi — I researched {company_name} from public signals only "
            "(sellers, listings, authentication workflow, stores, expansion). "
            "I sketched a possible ops automation around seller payout reconciliation "
            "and authentication exception tracking. I'm not assuming this is your exact "
            "problem — it just looked like a workflow that could get painful at scale. "
            "Worth a 15-min call to check if any of it is real for you?"
        ),
        "_note": "offline fallback (no ANTHROPIC_API_KEY); refine before sending",
    }


def _llm_outreach(company_name, claims, conflicts, candidate_hyps, settings) -> dict | None:
    try:
        import anthropic

        client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        payload = {
            "company": company_name,
            "claims": [c.to_dict() for c in claims],
            "conflicts": [c.to_dict() for c in conflicts],
            "candidate_hypotheses": candidate_hyps,
        }
        msg = client.messages.create(
            model=LLM_MODEL,
            max_tokens=2000,
            system=_SYSTEM,
            messages=[{"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
        )
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        return json.loads(text[text.find("{") : text.rfind("}") + 1])
    except Exception:
        return None
