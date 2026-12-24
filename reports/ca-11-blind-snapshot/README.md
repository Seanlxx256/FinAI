# CA11 blind snapshot — SEC T+1 index-date update

Published: 2026-12-24

## Headline

Required-completeness primary score (D excluded):

- **209 / 229 = 91.27%**
- A / B / C / D = **121 / 88 / 20 / 0**

This preserves the original forward-only construction and adds only the **two modified SEC T+1 cases**:

- original 229-case live baseline: 176 / 229;
- deterministic runtime C-case repairs: 199 / 229;
- eight targeted live retests (six MIAX/OCC special-cash notices + AXP and ABBV issuer-origin recoveries): 207 / 229;
- **SEC T+1 targeted retests only** for BGSF and ABIO:
  - `180_BGSF_2025-09-17` → A (was C);
  - `182_ABIO_2024-08-27` → A (was C);
  - **209 / 229 = 91.27%**.

The two retests used the mainflow blind engine against the updated index dates, with the same per-case model budget as the prior target retests. No full 229 rerun was performed.

## SEC T+1 index dates

The two update references keep their stable event IDs but use the SEC public filing/availability date as the search/index date:

| Reference | Issuer release | SEC filing/index date | Task |
|---|---|---|---|
| `CA-special-cash-01-update-20250916` | 2025-09-16 | **2025-09-17** | `180_BGSF_2025-09-17` |
| `CA-special-cash-11-update-20240826` | 2024-08-26 | **2024-08-27** | `182_ABIO_2024-08-27` |

The issuer release date is retained separately as `issuer_release_date`; the SEC dates are recorded as `sec_filing_date` / `index_date`. This is the source-availability correction described in `docs/ca-sec-tplus1-intake-policy-20261222.md`, not a sliding of unrelated dates.

## Ground truth and audit status

- GT file: `reports/ca-final-target-retest-20261223/groundtruth-229-candidate.json`
- The 229-reference candidate remains **REVIEW_CANDIDATE_NOT_FROZEN**. The frozen pointer `data/ca-gt-frozen-current.json` was **not** changed.
- The strict-T 207 snapshot is preserved at `reports/ca-11-blind-snapshot-pre-sec-t1-20261224/`.
- The two target runs: `runs/ca-sec-t1-target-retest-20261224/`.
- The recomposed 229 run: `runs/ca-final-combined-sec-t1-20261224/`.
- The prior eight-target retest remains at `runs/ca-final-target-retest-20261223/`.

## Metrics

- Required completeness: **209/229 passed; 20 C**.
- Value-and-status passed: 194/229; complete with status issues: 15.
- Event found but required fields incomplete: 10; event missing: 10.
- Event recall: 219/229 (95.6%).
- Value accuracy (contract): 704/746 (94.4%).
- Status accuracy: 916/976 (93.9%).
- Strict explicit value hits: 565/746.
- The legacy diagnostics (`verified` / `indicative` / `blocked`) remain separate from the required-completeness primary metric.

## Remaining C cases

The 20 remaining C cases are the known residual set, not regressions introduced by this update:

- six of the 15 GT-pending references: BAC, PRG, CART, RMBS, MPTI, LEE;
- remaining stock split/dividend ex-date or ratio gaps;
- four legacy regular-cash source-discovery gaps (DOV, MAR, MCD, MSFT; plus BAC above);
- later buyback event-date / execution-ratio gaps;
- one residual GNTY notice gap and one merger schema residual (`CA-merger-14-u1`).

BGSF and ABIO are no longer in this residual set.

## Reproduce the published data

```bash
python tools/publish_ca11_snapshot.py \
  --run-dir runs/ca-final-combined-sec-t1-20261224 \
  --snapshot-dir reports/ca-11-blind-snapshot \
  --groundtruth reports/ca-final-target-retest-20261223/groundtruth-229-candidate.json

python tools/refresh_webapp.py \
  --run-dir reports/run-snapshot-2026-12-16 \
  --blind-dir reports/ca-11-blind-snapshot
```
