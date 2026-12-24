# CA live baseline — 2026-12-24 (no postprocessing)

Primary KPI run now exists: **current code, 229 tasks, blind inputs only, one
attempt per case, no offline repair layer**, four workers, `gpt-6.1-sol`
(OpenAI / `macos_curl`). This is a new model baseline; it is not comparable to
the historical `deepseek-v4.1-flash` 176/229 number.

## Headline

| Stage | Passed | A / B / C / D | Note |
|---|---:|---|---|
| 4-worker pilot (20 tasks) | 17/20 | 16 / 1 / 3 / 0 | 120s; 0 failed/timeout; validated 4-worker mechanics |
| **Raw full single run (229)** | **189/229 = 82.53%** | **112 / 77 / 40 / 0** | 4 workers, 2971.86s (49.5min), 0 failed/timeout; environment lacked pypdf (see below) |
| Env-corrected composite | 199/229 = 86.90% | 112 / 87 / 30 / 0 | raw run + 10-case suspension live retest after pypdf fix |
| Env + exchange-tool composite | 205/229 = 89.52% | 118 / 87 / 24 / 0 | + 6/7 special-cash live retest with exchange notices |

The last two rows are **composites of a full run plus targeted live retests**,
not a single uninterrupted 229 run. They are shown to document the validated
tool fixes; the clean full rerun with fixes is the next step before treating
205 as a new primary baseline. The 219/229 offline-repaired snapshot is not a
live baseline and remains a diagnostic upper bound.

## Raw full run details

- Command: `python3 tools/run_ca_live_baseline.py --run-dir runs/ca-live-baseline-4w-20261224 --workers 4 --model required`
- Model: `gpt-6.1-sol` via `api.openai.com`, `macos_curl`; no GT fields in prompts.
- 229/229 completed, 0 failed, 0 timeout; 805 model calls (73 cached),
  640,386 input tokens, 136,235 output tokens.
- Per-case duration: mean 51.8s, median 37.9s, P90 102.1s, max 229.15s.
  Wall time 2971.86s; 4 workers effectively overlapped the cases.
- Required completeness: **189/229 = 82.53%**; A/B/C/D = 112/77/40/0.
- Event found: 205/229 (89.52%); contract value 649/746 (87.0%);
  strict explicit 519/746 (69.6%); status 866/976 (88.7%); fabricated 9.
- value-and-status passed 176; complete with status issues 13;
  event missing 24; event found but fields incomplete 16.
- Artifacts: `runs/ca-live-baseline-4w-20261224/` (ignored local run dir;
  `baseline-run.json`, `evaluation.json`, `manifest.json`, per-case outputs/logs).
- Machine-readable summary: `reports/ca-live-baseline-20261224/summary.json`.

### What the raw run exposed

**Environment gap: missing pypdf.** The checkout had no importable `pypdf`
(the vendored `docs/_pypdf` directory was absent and system pip could not write
to user site). All 10 `TRADING_SUSPENSION` cases captured the SEC 12(k) PDF but
parsed it to empty text, so the raw run reported 0/10 for that family. Installing
`pypdf` into the ignored `docs/_pypdf` and wiring that path into
`d2d/content/pdf.py` fixed the parser. A targeted **live retest of the 10
suspension tasks** then produced **10/10 B** in 33.78s, 10 model calls.
This is an environment/parser fix, not a model improvement.

**Tool gap: exchange notices were opt-in.** The baseline ran without
`--exchange-notices`. The 7 special-cash C cases were first retested with the
flag before the PDF path fix and all failed because the OCC memo PDFs parsed to
`binary_unhandled`. After the pypdf path fix, the same 7-case live retest gave
**6/7 A** (SIGA, ORI, COST, ETD, TDG, SWI) in 188.37s; GNTY remained C
(the expected memo #57278 was not found by the exchange lookup). The exchange
notice path is a general agent tool, but it is currently opt-in;
making it a default conditional fallback needs a fresh full run to verify no
false positives/regressions.

**LLM supervision experiment.** The 5 M&A regressions in the raw run
(MBWM, IBCP, WAFD, WBA, PAYX) were all model-extraction mistakes:
wrong target/acquirer identity, wrong agreement year, etc. A 5-case live retest
with the existing `--review-candidates --step-critic` flags improved 0/5 to
**1/5** (IBCP), at 31 calls and 241s for the 5 cases. The flags are not a
free win; they need more targeted design and cost control before becoming
default.

## Environment-corrected C set (30 rows)

After the 10 suspension cases are restored to B:

- 14 event missing: AROW, BAC, DOV, MAR, MCD, NEE, SIGA, ORI, GNTY, COST, ETD,
  LQR, MPTI, LEE.
- 16 field failures: split 3 (NRIM ex-date, MFON ratio, SGN ex-date), special
  cash ex-date 2 (TDG, SWI), merger 5 (MBWM, IBCP, WAFD, WBA, PAYX), MSFT
  currency, ZYME buyback ratio, `CA-merger-14-u1` schema, buyback review02 3
  (PRG, CART, RMBS).
- After the exchange-notice/PDF fix retest, 6 of the 14 missing events are A
  (SIGA, ORI, COST, ETD, TDG, SWI) and GNTY remains C; the composite becomes
  205/229 (A118/B87/C24). 
- The 3 split cases, `CA-merger-14-u1`, and the review02 buyback/rights cases
  include known source/GT/schema conflicts; they should not be patched offline.

## Next steps

1. Make the pypdf dependency preflight part of the baseline runner (done for
   `TRADING_SUSPENSION`), and keep `docs/_pypdf` installation in setup docs.
2. Decide how to make exchange-notice recovery a general, conditional agent
   tool (currently opt-in); rerun a full 229 with the defaulted tool to verify
   the 205 composite and check for false positives.
3. Improve live-loop M&A verification and identity extraction; the existing
   review/critic flags only fixed 1/5 and doubled latency.
4. Add a general source-discovery fallback for issuer IR/web and later-filing
   updates for regular cash / LQR / GNTY, without offline row patches.
5. Only after that, compare against this raw baseline on the same model,
   workers, budgets, and cache policy; report a clean single-run number.
