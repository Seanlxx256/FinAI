# MERGER_AND_ACQUISITION Ground Truth Freeze — 2026-12-15

## Files

- `data/ca-merger-candidates-20261215.json`
- `data/ca-merger-groundtruth-20261215.json`
- `data/ca-merger-groundtruth-20261215.sha256`

## Freeze

```text
schema_version: ca-merger-groundtruth-v1
dataset_status: frozen
frozen_at: 2026-12-15
reference_count: 20
content_sha256: 6b99aaed880b0b23ba50d07581bc06cfe7fa1b6d7cfc7bc10f448b8214d71b43
```

## Events

```text
SPR   IR    BY    MBWM  IBCP  TCBX  COLB  WAFD  FULT  ONB
CBSH  WBA   PAYX  CSGP  UNP   EBC   NBBK  BHRB  AFBI  QXO
```

## Status

```text
frozen                  20
partial_not_disclosed    0
```

## Fields

Each reference stores:

```text
acquirer
target
transaction_structure
consideration_type
cash_per_share
exchange_ratio
currency
status
```

## Exclusions

- Stage-only filings (shareholder approval, completion, election materials) were replaced by first definitive merger agreement announcements.
- Duplicate target/acquirer filings were removed:
  - Columbia/Pacific Premier
  - Eastern/HarborOne
  - Burke & Herbert/LINKBANCORP
- Non-definitive documents were excluded:
  - Union Pacific/Norfolk Southern advanced-discussions release (replaced by 2025-07-28 definitive agreement)
  - QXO/Beacon proposal (replaced by 2025-03-20 definitive merger agreement)
  - Vincerx term sheet
  - Bioethics letter of intent

## Verification

- All 20 source URLs returned HTTP 200.
- Acquirer, target, structure, consideration type, and consideration terms were checked against official SEC filings.
- No agent outputs were used.
