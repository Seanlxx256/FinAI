# CA live baseline — 2026-12-24 (no postprocessing)

**Primary KPI:** one uninterrupted, current-code, 229-task blind live run with
**no offline repair layer**, four workers, `gpt-6.1-sol` (OpenAI / `macos_curl`),
pypdf available, and exchange-notice recovery default-on.

This is a **new model baseline**; it is not a paired comparison with the
historical `deepseek-v4.1-flash` result (176/229).

## Primary result — clean full run

| Field | Value |
|---|---:|
| Run | `runs/ca-live-baseline-4w-exnotices-20261224` |
| Required completeness | **206 / 229 = 89.96%** |
| A / B / C / D | **119 / 87 / 23 / 0** |
| Event found | 219 / 229 (95.63%) |
| Contract value | 701 / 746 (93.97%) |
| Strict explicit value | 564 / 746 (75.60%) |
| Status accuracy | 917 / 976 (93.95%) |
| Fabricated fields | 9 |
| value-and-status passed | 193; complete with status issues: 13 |
| event missing / fields incomplete | 10 / 13 |
| Wall time | 2691.15s (44.85 min), 4 workers |
| Cases | 229/229 completed, 0 failed, 0 timeout |
| Duration | mean 46.8s, median 33.0s, P90 99.4s, max 212.1s |
| Usage | 818 model calls (76 cached), 656,412 input / 138,942 output tokens |

No postprocessing step was applied to this snapshot. `manifest.baseline_protocol`
records `no_offline_postprocessing=true`, `workers=4`, `exchange_notices=true`,
`review_candidates=false`, `step_critic=false`, and the exact budgets.
The 219/229 offline-repaired snapshot remains a **diagnostic upper bound** and
is not the primary score.

## History: first raw run and fixes validated before the clean run

The first raw full run (`runs/ca-live-baseline-4w-20261224`, same model, 4
workers) gave **189/229 = 82.53%** (A112/B77/C40/D0, 2971.86s, 0 failed/timeout).
Its C set exposed two environment/tool gaps, not model failures:

1. **Missing pypdf** — all 10 `TRADING_SUSPENSION` cases parsed SEC 12(k) PDFs
   to `binary_unhandled`. Installed `pypdf` into ignored `docs/_pypdf` and wired
   it into `d2d/content/pdf.py`; a live retest of the 10 cases gave **10/10 B**
   (33.78s, 10 calls).
2. **Exchange notices were opt-in** — the raw run did not enable
   `--exchange-notices`. After the pypdf path fix, a 7-case special-cash live
   retest with the flag gave **6/7 A** (188.37s; GNTY remains C).
   Exchange-notice recovery is now **default-on** in `run_ca_blind_agent.py` and
   `run_ca_live_baseline.py`; a 20-case 4-worker pilot (118.05s, 17/20) showed
   no impact on non-triggering cases. The clean run validates it: 6 special-cash
   cases became A and no non-C row regressed.

Transition from the first raw run to the clean run: **17 C → A/B, 0 A/B/C
regressions** (10 suspension C→B, 6 special-cash C→A, and IBCP C→A on the rerun;
IBCP's change is run-to-run/model variance, not a targeted change).

A supervision experiment on five M&A regressions with
`--review-candidates --step-critic` changed 0/5 to 1/5 at 31 calls / 241s. It is
not default; it is too costly for the coverage gain.

## Remaining C (23 rows)

- **Event missing (10):** AROW, BAC, DOV, MAR, MCD, NEE, GNTY, LQR, MPTI, LEE.
  Mostly missing source discovery: regular-cash issuer releases / IR pages
  blocked (BAC, DOV, MAR, MCD, NEE), a special-cash notice (GNTY), a stock
  dividend press release (LQR), or GT-pending rights (MPTI, LEE).
- **Field failures (13):** split conflicts 3 (NRIM, MFON, SGN), merger 4
  (MBWM, WAFD, WBA, PAYX) plus the `CA-merger-14-u1` schema residual, MSFT
  currency, ZYME buyback ratio, and 3 review02 buyback rows (PRG, CART, RMBS).
- Known GT/source/schema conflicts should not be patched offline. The 5
  GT-pending references remain PRG, CART, RMBS, MPTI, LEE.

## Next loop work (after this baseline)

1. Integrate a **web-search fallback** into the live loop. Feasibility probe:
   OpenAI Responses web search returns official issuer URLs; it cost ~12.6k
   input tokens, above the 20k per-case budget's 16k reservation after normal
   calls. The next iteration needs a separate/adjusted search budget and a
   no-capture fallback that turns web results into routable official docs.
   Target: regular cash BAC/DOV/MAR/MCD/NEE, LQR, GNTY, and issuer-IR robots
   gaps.
2. Improve **M&A verification/extraction** for identity/date errors; the
   existing review/critic flags only recovered IBCP in 5 attempts.
3. Do not touch GT/schema conflicts or use offline repairs in the primary score.
4. Compare the next iteration against this clean baseline with the same model,
   workers, budgets, and cache policy; recheck pypdf and exchange-notice
   preconditions in the runner.

## Artifacts

- `reports/ca-live-baseline-20261224/summary.json` — machine-readable results
- `runs/ca-live-baseline-4w-exnotices-20261224/` — primary clean run (local, ignored)
- `runs/ca-live-baseline-4w-20261224/` — first raw run, 189/229 (local, ignored)
- `runs/ca-live-pilot-4w-exnotices-20261224/` — 20-case default-on pilot
- `runs/ca-live-suspension-retest-20261224/` — 10-case pypdf live retest
- `runs/ca-live-special-cash-exnotices-pypdf-7-20261224/` — 7-case exchange-notice retest
- `runs/ca-live-merger-critic-5-20261224/` — review/critic experiment
