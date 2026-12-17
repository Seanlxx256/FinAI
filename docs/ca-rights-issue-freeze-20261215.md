# RIGHTS_ISSUE Ground Truth Freeze — 2026-12-15

## Files

- `data/ca-rights-issue-candidates-20261215.json`
- `data/ca-rights-issue-groundtruth-20261215.json`
- `data/ca-rights-issue-groundtruth-20261215.sha256`

## Freeze

```text
schema_version: ca-rights-issue-groundtruth-v1
dataset_status: frozen
frozen_at: 2026-12-15
reference_count: 10
content_sha256: 37e3f90189805b99df5191c20ae2097dbb624a207190c79e99a2788f8db25bed
```

## Events

```text
VATE  2024-02-26
RMBL  2024-11-12
SEG   2024-09-10
PLSE  2024-03-28
KLXE  2026-08-06
LEE   2025-11-10
MPTI  2025-02-20
EOSE  2026-07-02
EP    2024-10-01
REEMF 2026-01-06
```

## Status

```text
frozen                  3
partial_not_disclosed   7
```

Missing fields in first announcements:

```text
VATE  subscription_price, subscription_period
RMBL  record_date, subscription_period, transferable
PLSE  record_date, subscription_period
KLXE  subscription_period
LEE   subscription_price, record_date, subscription_period, transferable
MPTI  subscription_price, subscription_period
REEMF subscription_period
```

These fields were not yet set at the first announcement and were not fabricated.

## Excluded later-stage documents

```text
DIRTT 2024-01-09   closing of prior rights offering
EOSE 2026-07-23    expiration/results (kept 2026-07-02 commencement)
PRHI 2026-02-27    closing (would use earlier 2026-01-28 filing if included)
GRPN 2024-01-22    closing of earlier rights offering
ITRM 2024-06-26    record-date confirmation after prior disclosure
```

## Verification

- All 10 source URLs returned HTTP 200.
- Event existence, subscription terms, record dates, and first announcement dates were checked against official SEC filings.
- KLXE announcement date 2026-08-06 is earlier than the 2026-08-10 SEC filing date; recorded as `ISSUER_FIRST`.
- No agent outputs were used.
