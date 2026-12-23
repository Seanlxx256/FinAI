# CA Engine Ground Truth v2.1 — Merged Freeze

Date: 2026-12-16  
Scope: US-only  
Status: frozen

## Files

```text
data/ca-engine-groundtruth-v2.1.json
data/ca-engine-groundtruth-v2.1.sha256
```

## What changed from v2

```text
v2 roots: 191
v2 later-date nodes: 9
v2.1 references: 200
```

The 9 later-date nodes are now part of the main frozen dataset:

```text
SITC  2024-10-02
CSGP  2025-02-28
BY    2025-04-01
ZYME  2024-10-31
ONIT  2026-11-05
SPRU  2025-05-15
VATE  2024-03-06
IBTA  2026-11-02
ZYME  2025-11-18
```

Root references remain as of their original announcement dates. Later nodes
carry cumulative fields plus `field_updates`.

## Reference-id repair

v1 and v2 had duplicate ids for the second ten `STOCK_SPLIT_REVERSE`
references. v2.1 repairs the namespace:

```text
CA-stock_split_reverse-01 … -10  (first ten, unchanged)
CA-stock_split_reverse-11 … -20  (second ten, repaired)
```

v1 and v2 files themselves are unchanged.

## Counts

```text
root_reference_count: 191
reference_count: 200
unique ticker+date pairs: 198
  (GE and DIS have multiple distinct events on the same ticker/date)
chains: 191
open chains: 68
complete chains: 103
not applicable: 20
```

Engine field statuses across all references:

```text
PRESENT                         616
NOT_DISCLOSED_AT_ANNOUNCEMENT   144
NOT_APPLICABLE                   48
DERIVED                           40
TOTAL                           848
```

No `GT_GAP` or `BLOCKED` status is present. Open chains remain a queue, not
a completeness claim.

Queue:

[ca-engine-groundtruth-v2-chain-queue.json](data/ca-engine-groundtruth-v2-chain-queue.json)

Missing fields:

[ca-chain-missing-fields-20261216.md](docs/ca-chain-missing-fields-20261216.md)

## Identity

```text
source v2 content_sha256:
  9110decaf1c8e6904a010b53e4550e3f52a6d79e35713b2786228b032755649b

source chain content_sha256:
  da12c05fb929198d6b7f908028d7e8f6e52310fa15d86cb5cd7731a096b29a3a

v2.1 content_sha256:
  a9d47c32e0fc119575f147181b43ac9695c68e72d49d929d3cd2c20e9640ec6f
```

## Same-day fields

Later-date references keep two field views:

```text
same_day_fields       fields disclosed by that date's announcement
cumulative_fields     fields known through that date
engine_fields         cumulative view retained for chain provenance
```

Evaluation uses `same_day_fields` for scoring.  Root references use the same
object for both same-day and cumulative views.

## Usage

`tools/run_ca_engine_benchmark.py` now defaults to v2.1.
Tasks are grouped by unique `(ticker, announcement_date)`; a task may own
multiple references.  `--issuer-ir` adds same-day registered issuer Q4
releases.

Tests: 112 passed.
