# CA live baseline — 2026-12-25 (default web-search, clean 229 run)

**Primary KPI:** one uninterrupted, current-default, 229-task blind live run
with **no offline repair/postprocessing**, four workers, `gpt-6.1-sol`
(OpenAI / `macos_curl`), pypdf, exchange-notice recovery default-on and the
new web-search fallback default-on.

This supersedes the 2026-12-24 clean 206/229 baseline. The 219/229
offline-repaired snapshot remains a **diagnostic upper bound**, not the score.

## Primary result

| Field | Value |
|---|---:|
| Run | `runs/ca-live-baseline-4w-websearch2-20261224` |
| Required completeness | **209 / 229 = 91.27%** |
| A / B / C / D | **123 / 86 / 20 / 0** |
| Event found | 223 / 229 (97.38%) |
| Contract value | 713 / 746 (95.58%) |
| Strict explicit value | 571 / 746 (76.54%) |
| Status accuracy | 931 / 976 (95.39%) |
| Fabricated fields | 9 |
| value-and-status passed / status issues | 196 / 13 |
| event missing / fields incomplete | 6 / 14 |
| Wall time | 2242.88s (37.38 min), 4 workers |
| Cases | 229/229 completed, 0 failed, 0 timeout |
| Duration | mean 39.0s, median 27.5s, P90 85.8s, max 190.5s |
| Usage | 850 calls (90 cached), 937,399 input / 142,903 output tokens |

Configuration recorded in the run manifest: `model=gpt-6.1-sol`,
`workers=4`, `exchange_notices=true`, `web_search=true`,
`review_candidates=false`, `step_critic=false`, no postprocessing; budgets
`max_model_calls=8`, `max_model_tokens=60000`, research actions 4 / plans 2 /
seconds 30, process timeout 240s.

## What changed since 206

The default loop now includes `d2d/ca_web_fallback.py` for **empty captures**.
It runs up to three targeted queries (general announcement → PRNewswire
dividend query → PRNewswire quarterly-cash-dividend query), filters to
issuer/SEC/wire hosts, checks SEC CIK, rejects listings, requires the issuer
name/ticker and the announcement date in page metadata/header, and then feeds
the fetched docs through the normal route → research → extraction → evidence
gates. No GT is used. `--no-web-search` remains available for controlled runs.

### Transitions from the 206 baseline

- **5 C→A:** DOV, MAR, MCD, MSFT, NEE.
  - DOV/MAR/MCD/NEE recovered missing regular-cash events via web search.
  - MSFT's issuer capture was empty in this run; web search recovered the
    Microsoft newsroom release and with it the previously missing currency.
- **1 A→C:** IBCP (`CA-merger-05`) — same M&A identity flakiness seen in earlier
  reruns (A→C→A→C across runs).
- **1 B→C:** ILMN (`CA-demerger_or_spin_off-08`) — model returned
  `stock_rate="1/6"` instead of the canonical `{"child":1,"parent":6}` dict.
  The field matcher handles colon/narrative forms but not plain slash; a
  general output normalizer is a next-loop candidate.
- Net: **209 vs 206**, B 87→86, C 23→20, no other changes.

Web search triggered for 12 tasks: DOV, MAR, MCD, MSFT, NEE, SIGA, COST, ORI,
GNTY, LQR, MPTI, LEE. Existing A/B cases (e.g. SIGA/COST via MIAX PDFs) remained
passing; the other unfixed empty captures stayed C.

## Remaining C (20)

- Event missing (6): `CA-stock-dividend-16`, BAC regular cash,
  `CA-special-cash-06-review02-20250918` (GNTY),
  `CA-stock-dividend-18-review02-20240212` (LQR), `CA-rights-07-review02-20250227`
  (MPTI), `CA-rights-06-review02-20260911` (LEE).
- Field/schema failures (14): split conflicts 3, demerger ILMN `stock_rate`,
  merger rows 04/05/08/12/13 plus `CA-merger-14-u1`, ZYME buyback ratio,
  buyback review02 rows 01/16/20. GT/source conflicts and GT-pending rows
  remain untouched by design.

## Next loop work

1. Canonicalize numeric `stock_rate` fractions in the agent output
   (`"1/6"` → `{"child":1,"parent":6}`) rather than relying on evaluator
   leniency; this should remove the ILMN B→C variance.
2. Improve M&A identity/date verification (IBCP, MBWM, WAFD, WBA, PAYX);
   existing review/critic flags are not worth their cost yet.
3. Keep web-search fallback reliability under observation (MAR needed the
   third query); use `--no-web-search` for paired ablations.
4. Do not use offline repairs in the primary score; do not patch GT conflicts.

## Artifacts

- `reports/ca-live-baseline-20261225/summary.json` — machine-readable results/transitions
- `reports/ca-live-baseline-snapshot-20261225/` — tracked webapp source (209)
- `reports/ca-live-baseline-20261224/` — previous 206 clean baseline and history
- `runs/ca-live-baseline-4w-websearch2-20261224/` — source run (local, ignored)
- `runs/ca-web-fallback-6g-20261224/` — final 6-case gate validation (4/6 A: NEE/MCD/DOV/MAR)
