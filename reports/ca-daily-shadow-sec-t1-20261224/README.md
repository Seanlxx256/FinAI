# Daily Follow-Up Shadow Validation — SEC T+1 update (2026-12-24)

## Bottom line

- **9 source-reviewed lifecycle events**, **47 daily checks**.
- **7/9 event success (77.8%)**: final required fields complete **and** event association confirmed.
- **7/9 final required complete**; **7/9 eligible events completed**; **7/9 follow-up disclosures detected**; **8/10 expected field updates applied**; **9/9 associations confirmed**.
- **0 wrong overwrites, 0 future-evidence violations, 0 duplicate target events**; historical snapshots preserved.
- All 47 checks remain source **PARTIAL** (SEC captured; configured `issuer_official` coverage incomplete). No check was `UNAVAILABLE`.
- Model health: 22 checks `HEALTHY`, 25 `NOT_REQUESTED`; 82 model calls, 61,855 input tokens, 10,597 output tokens.
- **GT is still a review candidate, not frozen**: `data/ca-lifecycle-groundtruth-v1.4-daily-support-01.json`.
- CA11 benchmark at this SEC T+1 layer: **209/229 = 91.27%** (A/B/C/D = 121/88/20/0); the later 2026-12-24 residual repair layer now puts the snapshot at **219/229 = 95.63%** (131/88/10/0), see `reports/ca-229-residual-repair-20261224/README.md`.

The prior strict-T daily result (5/9) is preserved at `reports/ca-daily-shadow-20261224/`.

## What changed

For SEC T+1, only BGSF and ABIO were retested. For the review-automation change, FF, SIGA, ETD, ABIO, GNTY and LQR were reevaluated; BGSF, ORI and COST were carried forward from the prior completed run.

| Event | Strict-T end | New SEC T+1 end | Checks | Result |
|---|---:|---:|---:|---|
| BGSF | 2025-09-16 | 2025-09-17 | 7 | A / event success |
| ABIO | 2024-08-26 | 2024-08-27 | 12 | A / event success |

The queue window is derived from the lifecycle GT `start`/`end`. After updating the index dates, re-running `tools/build_ca_daily_queue.py` produced `runtime-jobs` with the extended ends automatically; the daily runner then searched the added day.

The final combined 9-event run is at `runs/daily-shadow-review-auto-20261224/`; the six review-policy reruns are at `runs/daily-review-auto-20261224/`, and the two fresh T+1 event runs are at `runs/daily-sec-t1-20261224/`.

## Evidence and field revisions

- **BGSF T+1**: the special-cash press release was accepted 2025-09-16 20:49:18 ET; SEC filing/index date is 2025-09-17. The 9/17 check found the 8-K and applied ex-date 2025-10-01 to the already-open 9/11 event. The event is now complete and `downstream_ready`.
- **ABIO T+1**: the 2024-08-26 release was accepted 2024-08-26 19:51:15 ET; SEC filing/index date is 2024-08-27. The 8/27 check found `amount_per_share=1.613` and `ex_date=2024-08-29`. The 1.59 → 1.613 change was auto-accepted because the later official evidence is attached, with this audit:
  - `field_revisions.amount_per_share.previous = 1.59`
  - `new = 1.613`
  - `reason = later_official_evidence`
  - no `pending_revisions` remains for that amount.
- Under the review-automation policy, ABIO's pre-existing semantic `rule_model_conflict` was downgraded to a warning because its required fields are complete and the field evidence is attached. ABIO is no longer `PENDING_REVIEW`; its amount revision audit is unchanged. The success metric requires final required fields + association, and does not gate on `review_status`.
- The ABIO source match is the same SEC exhibit `ea021246201ex99-1_arcabio.htm`, filed under a Rule 425 accession rather than the GT 8-K accession. The evaluator now accepts the same SEC document basename as source-equivalent; the original GT source URL is unchanged.

The auto revision is controlled, not a generic overwrite:

1. the changed value has valid field evidence;
2. the previous event already has its own evidence with a strictly earlier available date;
3. the event is uniquely linked;
4. the new binding is official and later;
5. association anchors, field conflicts, missing required fields, ambiguous links, low confidence and missing evidence remain pending review; a semantic flag on an otherwise complete, directly evidenced event is retained as a warning only.

## Review automation policy

The daily review gate now treats missing fields, real field conflicts/ambiguity, low confidence and unresolved semantic conflicts as human-review conditions. A semantic `rule_model_conflict` / `model_grounding_incomplete` is downgraded to `review_warnings` when required fields are complete and the event is uniquely linked; it no longer keeps the case in `PENDING_REVIEW`. Resolved review state and pending revisions are recomputed on each sweep instead of remaining permanently sticky.

Final 9-event state:

- **Human review (2)**: GNTY (missing ex-date; OCC/MIAX memo not found), LQR (missing ex-date; issuer origin HTTP 302).
- **Complete, review cleared (4)**: FF, ABIO, SIGA, ETD. Their semantic flags remain as `review_warnings`.
- **Clean (3)**: BGSF, ORI, COST.
- `downstream_ready` is now **7/9** (previously 3/9); event success remains **7/9**.
- The review queue is reduced from 5/9 cases to 2/9 cases (60% fewer), without changing the event-success metric.
- All 47 source checks remain `PARTIAL` because configured `issuer_official` coverage is incomplete; this is a source-coverage issue separate from per-event review.

The filtered search review queue is now `reports/ca-11-blind-snapshot/review-queue.json`: 10 C + 2 low-confidence A/B; 5 GT-pending. The runtime search extraction and `case_state` logic were not changed.

## Passing events

FF, SIGA, ORI, COST, ETD, **BGSF**, **ABIO**.

## Remaining failures

| Ticker | Failure |
|---|---|
| GNTY | MIAX alert search returned no candidates; OCC memo #57278 (2025-09-18, ex-date 2025-09-19) was not fetched. |
| LQR | Verified issuer IR origin returned HTTP 302; the 2024-02-12 issuer release was not captured, leaving stock-dividend ex-date 2024-03-04 missing. |

## Source/audit files

- Final 9-event daily run: `runs/daily-shadow-review-auto-20261224/`
- Six review-policy reruns: `runs/daily-review-auto-20261224/`
- Fresh BGSF/ABIO T+1 event runs: `runs/daily-sec-t1-20261224/`
- Final result: `reports/ca-daily-shadow-sec-t1-20261224/result.json`
- Previous review-state snapshot: `reports/ca-daily-shadow-sec-t1-20261224-pre-review-auto/`
- Strict-T daily baseline: `reports/ca-daily-shadow-20261224/`
- 229 T+1 snapshot: `reports/ca-11-blind-snapshot/` (209/229; strict-T 207 snapshot preserved)
- Search review queue: `reports/ca-11-blind-snapshot/review-queue.json` (20 C + 2 low-confidence; 6 GT-pending)
