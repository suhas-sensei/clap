---
name: start
description: >
  Agency outbound cycle: discover a real, established-but-not-big startup
  (10-500 employees, FMCG or tech, recent traction), deep-scrape every public
  data source via the clap pipeline, find real operational caveats, generate
  4-5 unique automation ideas, draft a short beautiful outreach email with the
  Calendly link, and send it. Use when the user types "start" (or /start).
---

# Agency outbound cycle ("start")

Run ONE full cycle of the outbound pipeline. Each invocation targets a NEW
company (never repeat a company already under `company-intel/` — check first).

## Fixed parameters
- Target profile: 10-500 employees, FMCG or tech, India-first, doing well
  recently (fresh funding round, strong revenue growth, or visible expansion).
  Does NOT need to be profitable. NOT unicorns/public companies.
- Recipient: ask the user, default `suhas.ghosal2002@gmail.com` (test mode).
- Calendly link: stored in `outbound/config.json` (`calendly_url`). If missing,
  use the placeholder and FLAG it to the user.
- Email account: Gmail via the claude.ai Gmail MCP tool (user must be
  authenticated; if not, run the authenticate tool and give the user the link).

## Steps
1. **Discover** — Tavily news search (TAVILY_API_KEY env), queries like
   "Indian D2C FMCG startup raised Series A <year>", "Indian SaaS startup
   funding <recent month>". Collect ~8-12 names, filter by the target profile,
   shortlist 3 with a one-line traction signal each. Show the table to the user.
2. **Pick** — choose the best (criteria: ops-heavy surface, fresh budget,
   small enough to buy instead of build, public caveat signal available).
   State why in 1-2 lines.
3. **Deep-scrape** — verify the official domain, then:
   `timeout 420 .venv/bin/python -m clap run "<Name>" <website> --country India
   --category "<cat>" --jina` with TAVILY_API_KEY set. This produces
   `company-intel/<slug>/` (source index, claims, conflicts, briefs).
   Recovery chain (Jina → Wayback → headless Playwright) is automatic; public
   logged-out pages only — never authenticate to scrape.
4. **Caveats → ideas** — read the scraped evidence (sentiment, financials,
   conflicts, job posts, policy pages). Derive 4-5 UNIQUE automation ideas,
   each tied to a specific evidence-backed pain (cite the source). Write them
   to `company-intel/<slug>/06_possible_automation_offers.md`.
5. **Email** — short (~120-150 words), specific, humble; lead with ONE
   observed signal (never "I noticed your reviews are bad"), offer the single
   best idea as a teaser, end with the Calendly link. Save to
   `company-intel/<slug>/08_outreach_email.md`. Show the user the draft.
6. **Send** — via Gmail MCP to the configured recipient with subject
   `<= 7 words`, plain text. In test mode (recipient = user's own address),
   send without further confirmation; for a REAL prospect address, always
   show the draft and get explicit confirmation first.
7. **Log** — append one line to `outbound/log.csv`:
   `date,company,website,status,recipient`.

## Guardrails
- Every claim in the email must trace to scraped evidence.
- No login-gated scraping, no personal-account automation, robots respected
  (recovery tiers are the sanctioned opt-in path).
- One company per cycle; quality over volume (~10 companies/day max cadence).
