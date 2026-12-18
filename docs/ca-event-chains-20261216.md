# CA Event Chains / Later-Date Ground Truth

Date: 2026-12-16  
Scope: US-only, engine v2.

## Why

A first announcement can omit fields that a later official filing supplies. The
original event is retained, and each later filing that supplies new required
fields becomes a separate ground-truth reference with its own announcement date
and its own task/evaluation row.

## Data model

```text
data/ca-engine-groundtruth-v2-chains.json
```

Top-level fields:

```text
chain_count
reference_count
open_chain_count
complete_chain_count
not_applicable_chain_count
chains
queue
references
```

Each chain:

```text
chain_id / root_reference_id
ticker
action_type / engine_action_type
initial_announcement_date
engine_required_fields
initial_missing_required_fields
reference_ids               all date nodes in the chain
latest_reference_id
latest_announcement_date
latest_missing_required_fields
status                      complete | open | not_applicable
updates                     [{reference_id, announcement_date, field_updates, source_url}]
```

Each later reference:

```text
reference_id
root_reference_id
chain_id
sequence
date_role = subsequent_filing
ticker
announcement_date           later official filing date
engine_fields               cumulative state through this date
field_updates               fields first filled on this date
missing_required_fields
source                      later official filing
```

## Event identity

The identity key is the economic corporate-action event, not the
`(ticker, announcement_date)` pair.

```text
same ticker/date, different events:
  keep separate references
  example GE 2021-11-09:
    GE HealthCare spin-off
    GE Vernova spin-off

same event, multiple announcements on the same date:
  merge sources/evidence into one reference

same event, different date and credible new fields:
  add a later-date chain reference

same event, different date and no new fields:
  skip the later node
```

DIS 2026-11-17 is one announcement but two $1.00 installment distributions
with separate record/payment dates; at the price-adjustment level they are two
cash-distribution events and remain two references.

## Reference requirement (not a complete timeline)

A chain is provenance/queue metadata, not a requirement to preserve every
intermediate CA announcement.

A later date becomes a saved reference only when:

```text
ticker + date resolves to an official CA announcement
and at least one credible field can be extracted or confirmed for that date
```

A later date that merely repeats the event without new fields may be omitted.
The chain therefore does not need to be a complete timeline.

## Independent testing

Every date node has its own task input:

```text
ticker + later announcement_date
```

`build_tasks()` produces a separate opaque task id. The chain relationship is
only used for queue management and evaluation diagnostics.

## Queue

```text
data/ca-engine-groundtruth-v2-chain-queue.json
```

Open chains contain:

```text
latest_announcement_date
latest_reference_id
missing_required_fields
search_status = needs_later_official_document_search
next_check_after
```

The queue is the source for the later search loop. Each successful later filing
adds a new reference; the chain is removed from open status only when all
engine-required fields are `PRESENT`, `DERIVED`, or `NOT_APPLICABLE`.

## Examples added

`SITC`:

```text
root:   CA-demerger_or_spin_off-05   2024-07-30
update: CA-demerger_or_spin_off-05-u1 2024-10-02
source: 2024-10-02 SEC 8-K
new fields:
  stock_rate = two Curbline shares per one SITC share
  ex_date    = 2024-10-01 (Spin Off Date)
remaining open:
  child_ccy
  child_issuance
```

`CSGP`:

```text
root:   CA-merger-14       2024-04-22
update: CA-merger-14-u1    2025-02-28
source: 2025-02-28 SEC 8-K
new field:
  stock_term = 0.03552 (Exchange Ratio)
chain status:
  complete
```

`BY`:

```text
root:   CA-merger-03       2024-09-30
update: CA-merger-03-u1    2025-04-01
source: 2025-04-01 SEC 8-K
updates:
  stock_term = 2.3539
  cash_term  = NOT_APPLICABLE
  cash_ccy   = NOT_APPLICABLE
chain status:
  complete
```

The root references are unchanged. Each update reference is an independent
later date node.

## Current state

```text
chains:             191
references:         200  (191 roots + 9 later updates)
open chains:         68
complete chains:    103
not applicable:      20
```

Later-date updates now include SITC, CSGP, BY, ZYME, ONIT, SPRU, VATE, IBTA,
and ZYME's later buyback ratio node.
The remaining unresolved fields are listed in:
`docs/ca-chain-missing-fields-20261216.md`.

No chain is marked complete while it still has `NOT_DISCLOSED_AT_ANNOUNCEMENT`
required fields. Those chains stay in the queue for later official-document
search.
