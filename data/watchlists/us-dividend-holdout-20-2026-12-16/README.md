# US dividend holdout-20 (2026-12-16): unseen issuers, no IR registry

## What this is
A sealed **entity holdout** for the US dividend benchmark, built to test whether
the rules-only pipeline generalises beyond the JGLO-46 development universe and
beyond its per-issuer discovery registry.

- **Cohort**: 20 US-listed large/mid-cap dividend payers — ABT, TXN, QCOM, CAT,
  MO, GIS, CPB, TJX, HLT, ETN, PCAR, BAX, SO, GS, BLK, UPS, TGT, UNP, LMT, MDT.
- **Exclusions**: none is in the JGLO-46 universe (`data/watchlists/jglo-us-46`)
  or in any prior holdout/acceptance/feedback/research50/evidence-binding
  watchlist; none had a ticker mention in `reports/`, `tools/`, `d2d/` or
  `tests/` before selection.
- **Selection caveat**: candidates were screened from a dividend-payer pool and
  names without a SEC-filed 2026 dividend disclosure were swapped out so the
  reference could be built from SEC first-party filings. This biases the cohort
  toward SEC-disclosing issuers (easier than IR-only issuers); it is **not** a
  random S&P sample.
- **Window**: 2025-12-01 .. 2026-12-07 (same window as the 40-case benchmark).
  One event per issuer: the latest ordinary common cash dividend declared in
  the window. Later declarations (e.g. ABT 2026-12-11, PCAR 2026-12-08,
  TJX 2026-12-08) are outside the fixed window.
- **Registry condition**: holdout tickers have **no JGLO IR registry entry**
  (no `ir_home`, no Q4 feed, no `ir_leads` URL). The generic EDGAR identity
  master (`data/security_master/us-identities.json`, 10,400 symbols) still
  resolves CIK; discovery therefore has **SEC EDGAR + XBRL as its only
  first-party source path** (IR discovery is `not_configured`).
- **Reference**: `data/us-dividend-holdout-20-gt.json` / `.csv` / `.sqlite`;
  each event carries a first-party SEC or issuer URL and quote. `ex_date` is
  derived with the US T+1 contract rule (`d2d.contract.derive_ex_date`), not
  quoted; `currency=USD` for US domestic common dividends. No optional fields
  are expected for these 20 events.
- **Freeze**: `data/us-dividend-holdout-20-freeze.json` records SHA-256 digests
  of protocol, universe, GT and SQLite before the run. Run with:
  ```bash
  python3 tools/run_incident_tasks.py --db data/us-dividend-holdout-20.sqlite \
    --start 2025-12-01 --end 2026-12-07 --research-policy rules --model off \
    --jobs 4 --no-retry --no-refresh-webapp \
    --out runs/model-local/us-dividend-holdout20-rules-2026-12-16
  ```
- **What it measures**: core6 accuracy, discovery coverage and wall time of the
  frozen rules-only pipeline on unseen issuers when the per-issuer routing
  registry is absent. It does **not** measure LLM-agent performance (provider
  returned HTTP 429) or the theoretical ceiling with an IR registry.
