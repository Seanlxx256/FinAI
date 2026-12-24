# CA11 blind snapshot — SEC T+1 update + 2026-12-24 residual C repair

Published: 2026-12-24

> **Metric policy note (2026-12-24).** This 219/229 snapshot is an
> **offline-repaired, combined diagnostic upper bound**, not the autonomous
> agent's primary score. From now on the primary KPI is the
> **no-postprocessing live baseline** produced by
> `tools/run_ca_live_baseline.py` (see
> [the live-baseline protocol](../../docs/ca-live-baseline-protocol-20261224.md)).
> The current clean no-postprocessing live baseline on `gpt-6.1-sol` is
> **209/229 = 91.27%** (A123/B86/C20/D0, 4 workers, pypdf present,
> exchange-notice recovery and web-search fallback default-on, 0
> failed/timeout); see
> [ca-live-baseline-20261225](../ca-live-baseline-20261225/README.md). The
> previous clean baseline was 206/229; the earlier raw run before the
> pypdf/exchange fixes was 189/229; the historical `deepseek-v4.1-flash`
> all-live baseline was 176/229.

## Headline

Required-completeness primary score (D excluded):

- **219 / 229 = 95.63%**
- A / B / C / D = **131 / 88 / 10 / 0**

This preserves the original forward-only construction and adds the later
targeted layers; it is **not** a fresh full 229-case live rerun:

- original 229-case live baseline: 176 / 229 (A/B/C = 96 / 80 / 53);
- deterministic runtime C-case repairs: 199 / 229;
- eight targeted live retests (six MIAX/OCC special-cash notices + AXP and ABBV issuer-origin recoveries): 207 / 229;
- **SEC T+1 targeted retests only** for BGSF and ABIO:
  - `180_BGSF_2025-09-17` → A (was C);
  - `182_ABIO_2024-08-27` → A (was C);
  - **209 / 229 = 91.27%** (upstream commit `9f043a8c5`);
- 10 source-backed residual repairs on 2026-12-24 (regular-cash discovery,
  GNTY special-cash update, LARK/LQR stock dividends, ZYME buyback ratio):
  - **219 / 229 = 95.63%** (this snapshot).

The SEC T+1 two retests used the mainflow blind engine against the updated
index dates, with the same per-case model budget as the prior target retests.
The residual layer is deterministic and makes **no model calls**. Details,
per-case caveats (including the GNTY source-date gap and the web-indexed MSFT
quote) are in [the residual-repair report](../ca-229-residual-repair-20261224/README.md).
The pre-residual 209 snapshot is at commit `9f043a8c5`; the strict-T 207
snapshot is preserved at `reports/ca-11-blind-snapshot-pre-sec-t1-20261224/`.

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
- Residual layer: `tools/recover_ca11_229_residuals.py`, `d2d/ca_residual_reextract.py`, `data/ca11-229-residual-evidence-2026-12-24.json`, `reports/ca-229-residual-repair-20261224/{README.md,changes.json}`.

## Metrics

- Required completeness: **219/229 passed; 10 C**.
- Value-and-status passed: 204/229; complete with status issues: 15.
- Event found but required fields incomplete: 7; event missing: 3.
- Event recall: 226/229 (98.69%).
- Value accuracy (contract): 735/746 (98.53%).
- Strict explicit value accuracy: 583/746 (78.15%).
- Status accuracy: 945/976 (96.82%).
- Fabricated fields: 11.
- The legacy diagnostics (`verified` 209, `indicative` 17, `blocked` 3) remain separate from the required-completeness primary metric.

## Search review queue

The offline human-review queue is `reports/ca-11-blind-snapshot/review-queue.json`:

- **12 items**:
  - **10 C completeness failures**;
  - **2 A/B low-confidence rows**: VATE 2024-02-26, TCON 2024-06-12.
- **5 GT-pending C cases**: PRG, CART, RMBS, MPTI, LEE.
- Policy: human queue = C completeness failures plus A/B predictions with `confidence.level=LOW`.
- The search extraction and runtime `case_state` logic were not changed. The A/B `human_review_required` / `awaiting_event_signoff` flags remain informational and do not by themselves enter this filtered human queue.

## Remaining C cases

The 10 remaining C cases are the known residual set, not regressions introduced by this update:

- five of the 15 GT-pending references: PRG, CART, RMBS, MPTI, LEE;
- stock split/dividend ex-date or ratio conflicts: NRIM, MFON, SGN, AROW;
- one merger schema residual: `CA-merger-14-u1` (CSGP follow-up node has only `stock_term`).

BGSF and ABIO are no longer in the residual set (fixed by the SEC T+1 layer).

## Reproduce the published data

The SEC T+1 209 base was published from `runs/ca-final-combined-sec-t1-20261224`;
the current 219 snapshot adds the residual layer on top.

```bash
# current snapshot already has the residual layer; this should print no_changes
python tools/recover_ca11_229_residuals.py --dry-run

# rebuild the 209 base from the SEC T+1 combined run, then reapply the residual layer:
python tools/publish_ca11_snapshot.py \
  --run-dir runs/ca-final-combined-sec-t1-20261224 \
  --snapshot-dir reports/ca-11-blind-snapshot \
  --groundtruth reports/ca-final-target-retest-20261223/groundtruth-229-candidate.json
python tools/recover_ca11_229_residuals.py --apply

python tools/refresh_webapp.py \
  --run-dir reports/run-snapshot-2026-12-16 \
  --blind-dir reports/ca-11-blind-snapshot
```
