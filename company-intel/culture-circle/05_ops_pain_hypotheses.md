# Operational Pain Hypotheses — Culture Circle

> These are **hypotheses, not facts.** Each is grounded in an observed public signal
> and labelled with the signal it derives from. The point is a credible conversation
> starter, not a diagnosis.

| # | Hypothesis | Grounded in (signal) | Why it hurts at scale |
|---|------------|----------------------|------------------------|
| 1 | **Seller onboarding / KYC / payout reconciliation** is increasingly manual | 4,000–7,000 verified sellers (publicly claimed); KYC-verified positioning | Payouts across thousands of sellers × orders × refunds × authentication outcomes is a reconciliation nightmare done in spreadsheets |
| 2 | **Catalog normalisation & dedup** across sellers | ~2.5M listings claimed; "Trivago for sneakers" price-comparison model | Same SKU listed by many sellers at many prices → matching, dedup, and price-integrity work grows superlinearly |
| 3 | **Inventory & channel reconciliation** | App + website + 3 physical stores (Delhi/Hyderabad/Pune) | Stock and orders split across online + offline → oversell, mismatch, and manual stock-sync |
| 4 | **Authentication QA + exception tracking** | SourceX 5-step + CheckCheck dual auth; counterfeit complaints in reviews | Every item needs an evidence trail; failed/edge authentications need routing, SLA, and audit — exactly where trust breaks (see `03`) |
| 5 | **Post-purchase support fragmentation** | Reviews cite hard-to-reach support across email/WhatsApp/Instagram/phone, bot-only first line | Order-status + refund + authentication queries scattered across channels → slow resolution, churn, bad reviews |
| 6 | **Cross-border complexity (UAE)** | UAE expansion (4 stores by end-2026) | New tax/pricing/catalog/logistics/support surface → duplicated ops unless systematised early |

## The throughline
Items 1, 4 and 5 converge on one daily reality for the ops/finance/support team:
**reconciling seller + order + authentication + payment + refund state across systems
by hand.** That convergence is the wedge for a single high-value automation (see `06`).
