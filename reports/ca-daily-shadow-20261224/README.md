# Daily Follow-Up Shadow Validation — 2026-12-24

> **Strict-T baseline (preserved).** The SEC T+1 update has now been retested for BGSF and ABIO only and supersedes this 5/9 result with 7/9. See `reports/ca-daily-shadow-sec-t1-20261224/README.md`. This file remains the strict-T record.

## Bottom line

- **9 source-reviewed lifecycle events**, **45 daily checks** (2024-02-02 → 2026-11-11).
- **5/9 event success (55.6%)**: final required fields complete **and** event association confirmed.
- **5/9 final required complete (55.6%)**; **5/9 eligible events completed**; **5/9 follow-up disclosures detected**; **5/10 expected field updates applied**; **8/9 event associations confirmed**.
- **0 wrong overwrites, 0 future-evidence violations, 0 duplicate target events**; historical snapshots preserved.
- All 45 checks are source **PARTIAL**: SEC capture completed, but the configured `issuer_official` coverage is still incomplete. No check was `UNAVAILABLE` in the final run.
- Model health: 20 checks `HEALTHY`, 25 `NOT_REQUESTED`; 62 model calls, 47,662 input tokens, 7,566 output tokens.
- **GT is a review candidate, not frozen**: `data/ca-lifecycle-groundtruth-v1.4-daily-support-01.json`. The frozen pointer for the 229 CA11 benchmark was not changed.
- CA11 benchmark at this strict-T baseline was **207/229 = 90.39%** (A/B/C/D = 119/88/22/0); the SEC T+1 layer moved it to 209/229 and the separate 2026-12-24 residual repair layer now puts the snapshot at **219/229 = 95.63%** (131/88/10/0). No mainflow announcement logic was changed for the daily queue.

## Passing events

FF, SIGA, ORI, COST, ETD.

## Remaining failures

| Ticker | Failure |
|---|---|
| BGSF | The 2025-09-16 SEC press release was captured, but the mainflow route produced merger/tender/spinoff actions instead of the special-cash follow-up; ex-date 2025-10-01 was not applied to the open event. |
| ABIO | The GT follow-up source is an SEC filing dated 2024-08-27; the strict event window ends 2024-08-26. This is the known SEC T+1 intake gap. |
| GNTY | The MIAX alert search returned no candidates, so OCC memo #57278 (2025-09-18, ex-date 2025-09-19) was not fetched. |
| LQR | The verified issuer IR origin returned HTTP 302 (homepage and Q4 feed), so the 2024-02-12 issuer press release was not captured; stock-dividend ex-date 2024-03-04 is missing. |

## What the daily queue adds

The queue is a **pre-registered wrapper around the mainflow search**, not a second extractor:

- Event windows, ticker, CIK/name and source policy are the only runtime inputs. GT fields, follow-up dates and answer URLs remain in the offline evaluator.
- A persistent daily ledger tracks events, missing fields, versions, follow-up state and source watermarks across the whole window.
- Daily-only bounded retries clear a transient `unreachable` SEC robots state and retry incomplete SEC captures up to two times. Permanent 401/403 host policies are left intact.
- Approved exchange/OCC documents are accepted as supplementary official evidence; coverage still reports the configured SEC/issuer contract separately.
- The existing mainflow exchange-notice discovery is used for open special-cash events; the mainflow route/research/extraction remains the extractor.
- The daily binder requires role-bearing dates and can recover the role sentence from the cited official body when the model quoted only the date.
- No daily run passes GT fields or future disclosure dates to the runtime.

## Reproduce

```powershell
python tools/build_ca_daily_queue.py `
  --lifecycle-gt data/ca-lifecycle-groundtruth-v1.4-daily-support-01.json `
  --config-dir config/ca-daily-shadow-v2

python tools/run_ca_daily_small.py `
  --run-name daily-shadow-9-fix-20261224 `
  --config config/ca-daily-shadow-v2 `
  --model-env E:\work\_UBS\combined-ca-1215\.env.ca-evidence

python tools/evaluate_ca_daily_small.py `
  --run-name daily-shadow-9-fix-20261224 `
  --out reports/ca-daily-shadow-20261224 `
  --lifecycle-gt data/ca-lifecycle-groundtruth-v1.4-daily-support-01.json `
  --all-source-reviewed --allow-review-candidate
```

The webapp reads `reports/ca-daily-shadow-20261224/result.json` through `webapp/build_data.py` and shows the same metrics in the **Part 2 · Daily Follow-Up · Live Shadow Queue** panel and the daily KPI card.

## Limits

This is a **shadow validation**, not a production accuracy claim. The daily runtime is GT-free, uses a review-candidate GT for scoring, and still has source/revision gaps: SEC T+1 intake for ABIO, a reliable MIAX/OCC alert index for GNTY, and issuer-origin coverage for BGSF/LQR. Source coverage is configured check completion, not market recall.
