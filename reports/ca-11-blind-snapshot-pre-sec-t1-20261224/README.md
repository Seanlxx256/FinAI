# CA11 blind snapshot — 229-reference targeted C repair

Published: 2026-12-23

## Headline

Required-completeness primary score (D excluded):

- **207 / 229 = 90.39%**
- A / B / C / D = **119 / 88 / 22 / 0**

This is the **combined targeted-repair result**, not a fresh full 229-case live rerun:

- original 229-case live baseline: **176 / 229 = 76.86%** (A/B/C = 96 / 80 / 53);
- current-code deterministic C-case repairs applied to that baseline: **199 / 229**;
- eight targeted live retests (six MIAX/OCC special-cash notices + AXP and ABBV issuer-origin recoveries): **8 / 8 A** → **207 / 229**.

The eight retest predictions were produced from a fresh empty source cache with the same per-case model budget as the pending-GT retest (8 calls, 20,000 tokens, four research actions, two plans, 30 seconds, 240-second process timeout). The six MIAX cases used the opt-in `--exchange-notices` path and verified the OCC memo's printed date, not the later MIAX alert-page date.

## Ground truth status

- GT file: `reports/ca-final-target-retest-20261223/groundtruth-229-candidate.json`
- It is a **REVIEW_CANDIDATE_NOT_FROZEN** 229-reference snapshot: the 15 references adjudicated in `reports/ca-gt-pending-review-20261223` replace their frozen rows; `CA-delisting-06` is excluded to retain the 229-case executable universe.
- The frozen pointer `data/ca-gt-frozen-current.json` was **not** changed.
- The older 200-reference webapp snapshot was backed up to `reports/ca-11-blind-snapshot-pre-229-20261223/`.

## Source and audit files

- Combined predictions and evaluation: `runs/ca-final-combined-20261223/`
- Final eight-case live retest: `runs/ca-final-target-retest-20261223/`
- 15-case pending-GT retest (final, full229 capture caps; 9/15 passed, 3 A + 6 B, 6 C): `runs/ca-pending-gt-retest-final-matched-20261223/`
- Method, per-case evidence and remaining-C discussion: `reports/ca-final-target-retest-20261223/README.md`

## Metrics

- Required completeness: 207/229 passed; 22 C.
- Value-and-status passed: 192/229; complete with status issues: 15.
- Event found but required fields incomplete: 10; event missing: 12.
- Event recall: 217/229 (94.8%).
- Value accuracy (contract): 696/746 (93.3%).
- Status accuracy: 908/976 (93.0%).
- Existing diagnostics that are not the primary metric (`verified` 197, `indicative` 20, `blocked` 12) remain separate from the required-completeness groups.

## Remaining C cases

The 22 remaining C cases are the known residual set, not regressions introduced by this repair. They include:

- six of the 15 GT-pending references: BAC, PRG, CART, RMBS, MPTI, LEE;
- remaining stock split/dividend ex-date or ratio gaps;
- four legacy regular-cash source-discovery gaps (DOV, MAR, MCD, MSFT; plus BAC above);
- later buyback event-date / execution-ratio gaps (ZYME and the reviewed PRG/CART/RMBS dates);
- two BGSF/ABIO-related special-cash update gaps and one residual GNTY notice gap;
- one merger schema residual (`CA-merger-14-u1`).

## Reproduce the published data

```bash
python tools/publish_ca11_snapshot.py \
  --run-dir runs/ca-final-combined-20261223 \
  --snapshot-dir reports/ca-11-blind-snapshot \
  --groundtruth reports/ca-final-target-retest-20261223/groundtruth-229-candidate.json

python tools/refresh_webapp.py \
  --run-dir reports/run-snapshot-2026-12-16 \
  --blind-dir reports/ca-11-blind-snapshot
```
