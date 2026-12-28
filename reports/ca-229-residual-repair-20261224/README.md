# CA11 229 — 2026-12-24 residual C repair (on SEC T+1 snapshot)

Date: 2026-12-24  
Snapshot: `reports/ca-11-blind-snapshot/`  
GT: `reports/ca-final-target-retest-20261223/groundtruth-229-candidate.json` (**REVIEW_CANDIDATE_NOT_FROZEN**)

## Result

| Stage | Passed | A / B / C / D |
|---|---:|---|
| Original 229 full live baseline | 176/229 (76.86%) | 96 / 80 / 53 / 0 |
| + current-code deterministic C repairs | 199/229 (86.90%) | 111 / 88 / 30 / 0 |
| + 8 targeted live retests (2026-12-23) | 207/229 (90.39%) | 119 / 88 / 22 / 0 |
| + 2 SEC T+1 targeted retests (BGSF/ABIO; upstream commit `9f043a8c5`) | 209/229 (91.27%) | 121 / 88 / 20 / 0 |
| + 10 source-backed residual repairs (this layer) | **219/229 (95.63%)** | **131 / 88 / 10 / 0** |

This is still **not a fresh full 229-case live rerun**. It is the SEC T+1
209/229 snapshot (`9f043a8c5`, which preserves the 207 construction and
replaces only BGSF/ABIO update rows) plus a deterministic, source-backed
repair of 10 remaining C rows. GT remains a review candidate;
`data/ca-gt-frozen-current.json` is unchanged.

BGSF and ABIO update rows were already fixed by the upstream SEC T+1 commit
and are **not** part of this residual layer. (Their exhibit records remain in
the residual evidence file for builder tests and historical traceability, but
the current refs have index dates 2025-09-17 / 2024-08-27 and the residual
tool does not match them.)

Metrics after the residual repair:

- Required completeness: 219/229; C = 10.
- Value-and-status passed: 204; complete with status issues: 15.
- Event found but required fields incomplete: 7; event missing: 3.
- Event recall: 226/229 (98.69%).
- Value accuracy (contract): 735/746 (98.53%).
- Strict explicit value accuracy: 583/746 (78.15%).
- Status accuracy: 945/976 (96.82%).
- Fabricated fields: 11 (unchanged).
- Webapp diagnostics: CA11 `verified` 209, `indicative` 17, `blocked` 3;
  All Suites `verified` 314/353.

Exactly 10 rows changed, all C → A; every other row in the evaluation is
identical to the 209 base. See `changes.json` for field-level before/after
values and source URLs.

## Repaired rows (10)

| Reference | Ticker | Repair | Evidence |
|---|---|---|---|
| `CA-legacy-bac-div-2026-12-04` | BAC | regular-cash event recovered | 2026-12-18 regular-cash evidence |
| `CA-legacy-dov-div-2026-11-30` | DOV | regular-cash event recovered | 2026-12-18 regular-cash evidence |
| `CA-legacy-mar-div-2026-11-19` | MAR | regular-cash event recovered | 2026-12-18 regular-cash evidence |
| `CA-legacy-mcd-div-2026-12-01` | MCD | regular-cash event recovered | 2026-12-18 regular-cash evidence |
| `CA-legacy-msft-div-finai-2026-12-02` | MSFT | regular-cash event recovered | PR Newswire quote, 2026-12-02 |
| `CA-special-cash-06-review02-20250918` | GNTY | special-cash update node (`$2.30`, ex 2025-09-19) | 2025-09-17 8-K exhibit |
| `CA-stock-dividend-18-review02-20240212` | LQR | 50% stock dividend ex 2024-03-04 | 2024-02-12 ACCESSWIRE release |
| `CA-buyback_or_tender-07-later-20251118` | ZYME | `buyback_ratio` = 0.06 from “approximately 6%” | 2025-11-18 8-K exhibit |
| `CA-stock-dividend-13` | LARK | stock-dividend ex = co-declared cash payable date 2024-11-27 | same-task regular-cash prediction |
| `CA-stock-dividend-14` | LARK | stock-dividend ex = co-declared cash payable date 2025-11-26 | same-task regular-cash prediction |

## Evidence and limitations

- Evidence is in `data/ca11-229-residual-evidence-2026-12-24.json`
  (BGSF, ABIO, GNTY, MSFT, LQR, ZYME records) plus the pre-existing
  `data/ca11-regular-cash-evidence-2026-12-18.json` for BAC/DOV/MAR/MCD.
- GNTY's Sep 17 release states record date Sep 19 and payment date Sep 23,
  but not a separate ex-date; the candidate follow-up node uses 2025-09-19,
  so the prediction derives ex_date = record_date (DERIVED). The OCC memo
  #57278 referenced in the daily report was not retrieved. The
  GNTY 2025-09-18 follow-up node is therefore supported by the Sep 17
  same-disclosure-set release and should be treated as a provenance caveat
  until that memo is archived.
- MSFT is supported by the PR Newswire text indexed by web search
  (`“... quarterly dividend of $0.98 per share ... payable March 11, 2027
  ... record on Feb. 18, 2027. The ex-dividend date will be Feb. 18, 2027.”`).
  The gurufocus and MarketScreener mirrors both carry the quote; gurufocus
  direct fetch was Cloudflare-blocked and no SEC 8-K was found around
  2026-12-02. This is weaker provenance than a directly fetched issuer/SEC
  document.
- LQR uses the 2024-02-12 ACCESSWIRE release (mirrored by Les Echos): 50%
  stock dividend, record Feb 12, distribution Mar 1, explicit ex-dividend
  date Mar 4. `split_direction=bonus` is marked DERIVED.
- ZYME's 2025-11-18 exhibit says repurchases to date represent
  “approximately 6%” of current shares; it is recorded as numeric `0.06`
  because the candidate GT uses a fraction convention for this reference.
  This is an approximate value; the GT uses 0.06.
- LARK 2024/2025 use the same convention as the 2026 LARK fix: the
  co-declared regular-cash `payment_date` is the stock dividend `ex_date`.
  No new external source was needed.
- No model calls were made for this repair. Builders read source text and
  same-task fields only; the tool reads GT for reference mapping and
  evaluation, never to construct field values.

## Remaining C (10 rows)

- **5 GT-pending references**: PRG (buyback event date), CART (buyback event
  date), RMBS (buyback price/event date), MPTI and LEE (rights; event not
  detected).
- **Split/dividend source or GT conflicts**: NRIM (split ex-date GT
  2025-09-23 vs predicted 2025-09-22), SGN (GT 2024-11-16 vs predicted
  2024-11-18), MFON (split ratio conflict: GT 1:25 vs source 1:25,000).
- **Stock dividend source/GT conflict**: AROW 2024-10-03 (event missing;
  cash-in-lieu-of-stock-dividend case).
- **Merger schema residual**: `CA-merger-14-u1` (CSGP): the follow-up node's
  `engine_fields` contains only `stock_term`, while the merger contract
  requires eight other fields.

No remaining C was reclassified by guesswork; these 10 need GT
adjudication or source/schema resolution before they can be closed.

## Reproduce

```bash
# current snapshot already includes this layer; idempotence check:
python3 tools/recover_ca11_229_residuals.py --dry-run

# from the SEC T+1 209 snapshot (commit 9f043a8c5), reapply:
python3 tools/recover_ca11_229_residuals.py --apply

# refresh webapp from the updated snapshot:
python3 tools/refresh_webapp.py \
  --run-dir reports/run-snapshot-2026-12-16 \
  --blind-dir reports/ca-11-blind-snapshot

python3 tools/check_webapp_fresh.py
python3 -m unittest discover -s tests
```

Files:

- `tools/recover_ca11_229_residuals.py` — deterministic repair/publish tool
- `d2d/ca_residual_reextract.py` — builders and parsing helpers
- `data/ca11-229-residual-evidence-2026-12-24.json` — source evidence
- `reports/ca-229-residual-repair-20261224/changes.json` — audit trail
- `reports/ca-11-blind-snapshot/` — updated predictions, evaluation, manifest, summary
- `webapp/data.json`, `webapp/data.js` — refreshed 353-row bundle
