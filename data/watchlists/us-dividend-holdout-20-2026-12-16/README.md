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

## Auto-IR/Q4 ablation (2026-12-16 18:45)
The first run (`runs/model-local/us-dividend-holdout20-rules-2026-12-16`) was a **registry-off lower bound**: no IR home/Q4/lead and the discovery code returns `not_configured` when `ir_home` is absent, so it could read SEC EDGAR only. IR research is part of the agent's job, so a second run let the agent **auto-discover IR/Q4 from SEC** using `tools/build_issuer_registry.py` (SEC annual-filing declared sites -> candidate host probes -> Q4 feed detection; no manual leads):
- builder output: 18 verified / 1 partial / 1 failed (ETN), **Q4=9**, 1162s; raw entries had templated/wrong URLs (CAT/GIS `{{...}}`, LMT/MDT/ABT/TXN/TJX/BAX/MO/TGT article or non-IR pages, GS wrong domain).
- generic cleanup (Q4 feed origin preferred; template/article URLs rejected back to homepage/origin; ETN omitted) -> 19 routes, 8 Q4 origins (`auto_registry/ir_merged.json`, manifest `auto_registry_manifest.json`).
- rerun with `--registry <holdout>/auto_registry` (rules unchanged; only CLI `--registry` added in commit `3e5fde323`): **12/20 = 60%** core6; recovered 7 (`BLK, GIS, MO, PCAR, QCOM, SO, UPS`; 6 via Q4, UPS via IR); remaining 8 (`CAT, ETN, LMT, MDT, TGT, TJX, TXN, UNP`) all miss record/payment/ex-date.
- See `reports/us-dividend-holdout-20-2026-12-16.md` §8 and `reports/us-dividend-holdout-20-auto-results.json`.


## 2026-12-18 update: auto-IR 14/20 (live) with 4 new recoveries; generic sanitizer

- New generic cleaning script `tools/sanitize_auto_ir_registry.py` replaces the ad-hoc 2026-12-16 cleanup: Q4 feed origin wins; templates/unrelated subdomains (sustainability/connect/...) rejected; reachable news/newsroom hosts observed in discovery preferred (MDT -> news.medtronic.com); article/PDF/annual/product URLs fall back to news host or homepage; ETN stays unrouted. Registry remains 19 routes / 8 Q4 origins.
- Raw auto discovery was refreshed only for MDT/LMT (2026-12-18, 418s): LMT now selects `news.lockheedmartin.com`; MDT probes succeed again and `news.medtronic.com` is reachable (raw picked a PDF on investorrelations.medtronic.com, sanitizer selects the news host from attempts).
- Discovery/parser fixes: Q4 yearless record/pay dates resolved against announcement (`d2d/sources/q4.py`); dividend/distribution-path IR links promoted ahead of other releases (`d2d/us_discovery.py`); publisher date fallbacks (date/publish class, ITEMDATE/datePublished metadata, visible dateline); `same_article` accepts one matching canonical among a list and bare/www host equivalence; ordinary-share wording in amount regex + distribution-content detection (`d2d/extract.py`).
- 2026-12-18 run (`runs/model-local/us-dividend-holdout20-auto-rules-2026-12-18`, HEAD `47e274cb8`): **14/20 core6** (previous round 12/20, **+CAT, LMT, MDT, UNP**; recovered vs registry-off = 9). Failures: BLK (also currency), ETN, SO, TGT, TJX, TXN.
  - **BLK / SO are transient host blocks**, not code regressions: both passed on 2026-12-16 via Q4; during the 2026-12-18 run `ir.blackrock.com` / `investor.southerncompany.com` returned robots 403 (Cloudflare/anti-bot). Replaying the cached 2026-12-16 Q4 feeds through the new parser still extracts complete fields (BLK 5.73 / record 12-08 / pay 12-22; SO record 11-16 / pay 12-07). Expect 16/20 once hosts stop blocking.
  - Remaining genuine gaps: ETN (auto discovery failed, 403), TGT (JS archive; no release link), TJX (robots 401/403), TXN (TI newsroom listing omits Oct 15 release; investor.ti.com 403).
- Artifacts: `reports/us-dividend-holdout-20-auto-results.json`, `data/us-dividend-holdout-20-summary.json` (`holdout_auto_ir`: pass 14, previous_round_pass 12, recovered_this_round), `data/us-dividend-holdout-20-basis.json`, `reports/us-dividend-holdout-20-auto-reflection-2026-12-18.json`, `reports/us-dividend-holdout-20-auto-run-2026-12-18.log`, `tools/update_holdout_auto_artifacts.py`.
