# CA Engine Ground Truth v2 — US-only Freeze

Date: 2026-12-16  
Status: frozen projection from v1  
Scope: US-only; franking excluded.

## Files

```text
data/ca-engine-groundtruth-v2.json
data/ca-engine-groundtruth-v2.sha256
```

## Identity

```text
source_dataset: data/ca-all-groundtruth-20261215.json
source_dataset_sha256: 6c772cc2d64ce3bc42c1a7f10f3bff4b59fb617309e00f11c0aff4a9ae4733b1
reference_count: 191
content_sha256: 9110decaf1c8e6904a010b53e4550e3f52a6d79e35713b2786228b032755649b
```

## Type distribution

```text
BUYBACK_OR_TENDER         20
DELISTING                 10
DEMERGER_OR_SPIN_OFF       10
MERGER_AND_ACQUISITION     20
REGULAR_CASH_DIVIDEND      41
RETURN_OF_CAPITAL          10
RIGHTS_ISSUE               10
SPECIAL_CASH_DIVIDEND      20
STOCK_OR_BONUS_DIVIDEND    20
STOCK_SPLIT_REVERSE        20
TRADING_SUSPENSION         10
TOTAL                     191
```

## Field status distribution

```text
PRESENT                         583
NOT_DISCLOSED_AT_ANNOUNCEMENT   137
NOT_APPLICABLE                   44
DERIVED                           40
TOTAL                           804
```

No `GT_GAP` status is present. No `BLOCKED` status is present.

## Scope

```text
US-only:
  franking excluded from required fields
  franking not marked as missing
```

## Mapping

```text
REGULAR_CASH_DIVIDEND       -> REGULAR_DIVIDEND
SPECIAL_CASH_DIVIDEND       -> SPECIAL_CASH
RETURN_OF_CAPITAL           -> RETURN_OF_CAPITAL
STOCK_SPLIT_REVERSE         -> STOCK_SPLIT_STOCK_BONUS
STOCK_OR_BONUS_DIVIDEND     -> STOCK_SPLIT_STOCK_BONUS
DEMERGER_OR_SPIN_OFF        -> SPIN_OFF
RIGHTS_ISSUE                -> RIGHTS_ISSUE
MERGER_AND_ACQUISITION      -> MERGER
BUYBACK_OR_TENDER           -> BUY_BACK
DELISTING                   -> engine_applicable=false
TRADING_SUSPENSION          -> engine_applicable=false
```

## Field status facts

- 40 regular dividend `ex_date` values were derived using the explicit US
  T+1 rule from `record_date`; one regular dividend had an explicit ex-date.
- Special dividends with no explicit ex-date were not derived because the
  non-derivable flag applies; they are `NOT_DISCLOSED_AT_ANNOUNCEMENT`.
- Spin-off `child_ticker`, `child_ccy`, `child_issuance`, and missing
  distribution terms are `NOT_DISCLOSED_AT_ANNOUNCEMENT` in the v1 projection.
- Buyback `buyback_price` and `buyback_ratio` are not present in v1; they are
  `NOT_DISCLOSED_AT_ANNOUNCEMENT`; event_date is present.
- Return-of-capital references are tax-character notices; no new cash
  distribution amount/ex-date in v1.
- `DELISTING` and `TRADING_SUSPENSION` are retained as CA events but have no
  engine required fields because the supplied engine table does not include
  them.
- v1 archive fields are retained under `archive_fields`; they are not the v2
  primary required fields.

## Incremental source verification

A targeted re-read of the 71 v2 events containing at least one
`NOT_DISCLOSED_AT_ANNOUNCEMENT` field was run against the existing v1 source
URLs. Eight candidates had an exact quote match. After semantic review, five
were applied:

```text
TTMI buyback_price
OPY  buyback_ratio
SITC child_ticker
ILMN child_ticker
BHR  amount_per_share
```

Three were rejected after review because the quote was not the required
per-share/ratio value:

```text
IR   cash_term       total upfront purchase price, not per-share cash
TCBX cash_term       cash election formula, not fixed per-share amount
CSGP stock_term      narrative consideration, not exchange ratio
```

Report:

```text
runs/ca-engine-v2-verify-20261216/verification.json
runs/ca-engine-v2-verify-20261216/manual_review.json
```

## Verification limitation

The incremental pass checked the 71 events that had missing engine fields
using their existing v1 official source URLs. The v2 is still a projection of
v1 and only the reviewed source findings above were added. A complete fresh
source re-read of every newly added field was not performed. The v1 source URLs
remain attached to each reference for follow-up verification.

## Tests

```text
python -m unittest \
  tests.test_ca_engine_gt_v2 \
  tests.test_ca_all_actions \
  tests.test_ca_agent \
  tests.test_ca_taxonomy \
  tests.test_task_profiles \
  tests.test_ca_pilot \
  tests.test_ca_extract \
  tests.test_event_contracts \
  tests.test_q4 \
  tests.test_ca_history \
  tests.test_ca_mapping \
  tests.test_ca_revisions
```

Result: 96 tests passed.

## Engine agent smoke

`tools/run_ca_engine_benchmark.py --ticker FTLF` passed on one task:

```text
event_found:           1/1
engine value accuracy: 4/4
engine status accuracy: 4/4
fabricated fields:     0
```
