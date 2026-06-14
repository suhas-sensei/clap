# Possible Automation Offers — Culture Circle

## Primary offer: Seller / Order / Authentication Reconciliation Sprint

**One-line:** Replace scattered manual checks with a single daily exception report
across seller, order, authentication, payment and refund state.

**Inputs (data bricks the company already produces):**
1. Seller inventory / listings
2. Customer orders
3. Authentication status (SourceX / CheckCheck outcomes)
4. Courier / delivery status
5. Payment gateway settlement
6. Refunds / returns
7. Seller payout rules

**Pipeline:**
```
inputs 1-7
   ↓ match + reconcile (order ↔ auth ↔ payment ↔ payout)
   ↓ detect exceptions (auth failed/pending, payout mismatch, refund stuck, oversell)
exception dashboard
   ↓
daily alerts to ops / finance / support
```

**Outcome:** one daily exception report instead of manual cross-checking across tools;
faster refund/auth resolution → fewer of the negative review themes in `03`.

---

## Why this offer (and not "you have inventory problems")
It is built from **observed signals**: thousands of sellers, millions of listings,
a per-item authentication promise, multi-channel selling, and public complaints about
refunds + support responsiveness. It targets the convergence point in `05` (items 1, 4, 5).

## Secondary / expansion offers
- **Authentication evidence vault + SLA tracker:** every item's legit-check artefacts, with exception routing and audit trail (defends the core trust promise).
- **Unified post-purchase support inbox:** consolidate email/WhatsApp/Instagram/phone order-status + refund queries; auto-pull order + auth + courier state into each ticket.
- **UAE launch ops kit:** cross-border catalog/tax/pricing/logistics templates so the new market doesn't duplicate manual ops.

## FMCG parallel (reusable template for the next vertical)
For distributor-heavy companies the analogous offer is an **Invoice + Inventory
Exception Sprint** (distributor invoices + POs + Tally/Zoho exports + warehouse sheets
+ quick-commerce reports → duplicate-invoice detection + GST checks + stock-mismatch +
expiry/batch risk + receivable mismatch). See `clap/queries.py` FMCG ladder.
