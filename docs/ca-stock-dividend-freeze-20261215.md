# STOCK_OR_BONUS_DIVIDEND Ground Truth Freeze — 2026-12-15

## Files

- `data/ca-stock-dividend-candidates-20261215.json`
- `data/ca-stock-dividend-groundtruth-20261215.json`
- `data/ca-stock-dividend-groundtruth-20261215.sha256`

## Freeze

```text
schema_version: ca-stock-dividend-groundtruth-v1
dataset_status: frozen
frozen_at: 2026-12-15
reference_count: 20
content_sha256: c31c867283f866db6da2e49e56d50cf4e2a5f69046da78e316cdc183680b8bb8
```

## Events

```text
DIT   2026-02-10
IMNN  2025-07-28
CLRO  2025-06-30
VABK  2026-11-10
SNFCA 2024-06-24
SNFCA 2025-06-30
SNFCA 2026-06-29
FNRN  2024-01-29
FNRN  2025-01-29
FNRN  2026-01-29
UWHR  2025-10-29
UWHR  2026-10-21
LARK  2024-10-30
LARK  2025-10-29
LARK  2026-10-26
AROW  2024-10-03
SCCO  2024-07-19
LQR   2024-02-01
METC  2024-11-20
GREH  2025-10-01
```

## Status

```text
frozen                  17
partial_not_disclosed   3
```

Missing fields in first announcements:

```text
UWHR 2025  record_date
LQR        distribution_date
GREH       distribution_date
```

No missing values were invented.

## Important exclusions

The following were excluded because they are **stock splits in the form of stock dividends**, not stock/bonus dividend events:

```text
SNEX  SFBS  SEZL  ODC  USLM  TPL  BBSI  FVCB
```

Historical references excluded:

```text
VABK 2024/2025 (annual meeting materials)
CBSH 2024/2025 (prior-year stock dividend references)
FVCB (25% stock dividend from 2022)
APG (historical preferred stock dividend)
```

Cash-dividend documents excluded:

```text
WAL  AUB  REG  RWT  IVR  FBIZ  UMH  BAC  SF
```

## Verification

- All 20 source URLs returned HTTP 200.
- Ratios, record dates, distribution dates and announcement dates were checked against official SEC filings.
- `FNRN` uses issuer release date 2026-01-29; SEC filing date is 2026-01-30.
- `LQR` uses issuer release date 2024-02-01; SEC filing date is 2024-02-02.
- No agent outputs were used.
