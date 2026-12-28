# CA Pilot Ground Truth Freeze — 2026-12-15

## Files

```text
data/ca-pilot-groundtruth-20261215.json
data/ca-pilot-groundtruth-20261215.sha256
data/ca-pilot-candidates-20261215.json
```

## Freeze metadata

```text
schema_version: ca-pilot-groundtruth-v1
dataset_status: frozen
frozen_at: 2026-12-15
reference_count: 50
content_sha256: 8c4d74624c4f0c8ab94042c2a6a6257deff2aa4270ff4ecbccc313f2b21b4fd4
```

## Coverage

```text
STOCK_SPLIT_REVERSE    20
BUYBACK_OR_TENDER      20
DEMERGER_OR_SPIN_OFF   10
TOTAL                  50
```

## Reference status

```text
frozen                  39
partial_not_disclosed   11
```

`partial_not_disclosed` means the field is absent from the first official announcement. It is recorded with:

```json
{
  "missing_required_fields": ["effective_date"],
  "field_status": {
    "effective_date": "not_disclosed_at_announcement"
  }
}
```

## Date relation

```text
SAME_DAY       14
ISSUER_FIRST    4
UNKNOWN        32
```

## Official date completion in this freeze

| Ticker | Field | Value | Source |
|---|---|---|---|
| GLAI | effective_date | 2024-01-29 | 2024-01-31 8-K |
| HBIA | effective_date | 2026-05-15 | later 2026-05-20 8-K |
| CSPI | effective_date | 2024-03-20 | 2024-02-21 release; market effective 2024-03-21 |
| SGN | announcement_date / effective_date | 2024-11-06 / 2024-11-16 | 2024-11-06 release + 2024-11-18 8-K |

HBIA and SGN record `field_as_of` where the field came from a later official filing.

## Remaining partial references

```text
MFON  STOCK_SPLIT_REVERSE   effective_date
FLEX  DEMERGER_OR_SPIN_OFF  distribution_ratio, record_date, distribution_date
SITC  DEMERGER_OR_SPIN_OFF  distribution_ratio, record_date, distribution_date
FDX   DEMERGER_OR_SPIN_OFF  distribution_ratio, record_date, distribution_date
ILMN  DEMERGER_OR_SPIN_OFF  record_date
HON   DEMERGER_OR_SPIN_OFF  distribution_ratio, record_date, distribution_date (2025-02-06)
LBTYA DEMERGER_OR_SPIN_OFF  distribution_ratio, record_date, distribution_date
HON   DEMERGER_OR_SPIN_OFF  distribution_ratio, record_date, distribution_date (2024-10-08)
GE    DEMERGER_OR_SPIN_OFF  distribution_ratio, record_date, distribution_date (HealthCare)
GE    DEMERGER_OR_SPIN_OFF  distribution_ratio, record_date, distribution_date (Vernova)
DD    DEMERGER_OR_SPIN_OFF  distribution_ratio, record_date, distribution_date
```

These values are not fabricated: several are disclosed only in later 8-K, Form 10-12B, or completion filings. A future v2 can add them with `field_as_of` and later source URLs.
