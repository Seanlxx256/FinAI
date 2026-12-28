# DELISTING Ground Truth Freeze — 2026-12-15

## Files

- `data/ca-delisting-candidates-20261215.json`
- `data/ca-delisting-groundtruth-20261215.json`
- `data/ca-delisting-groundtruth-20261215.sha256`

## Freeze

```text
schema_version: ca-delisting-groundtruth-v1
dataset_status: frozen
frozen_at: 2026-12-15
reference_count: 10
content_sha256: fcf31fafe2f4e679a41a5951697b2ef5beea19b3bb1c6d7a68c4f999236f266d
```

## Events

```text
SSRM  2025-03-03  ASX
INDV  2025-06-02  LSE
TCON  2024-06-12  Nasdaq
SYRS  2025-02-28  Nasdaq
HYZN  2025-02-20  Nasdaq
LASE  2024-08-20  Nasdaq
UPLD  2026-12-08  Nasdaq
GLBZ  2025-12-12  Nasdaq
SANW  2025-07-14  Nasdaq
AFIB  2024-05-17  Nasdaq
```

## Status

```text
frozen                  3
partial_not_disclosed   7
```

Missing fields:

```text
INDV  last_trading_date, effective_date
TCON  effective_date
SYRS  last_trading_date
HYZN  last_trading_date
LASE  reason, voluntary, last_trading_date, effective_date
SANW  last_trading_date
AFIB  effective_date
```

No missing values were fabricated.
