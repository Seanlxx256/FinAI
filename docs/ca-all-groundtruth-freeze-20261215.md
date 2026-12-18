# Corporate Actions Ground Truth — Final Freeze (191)

Date: 2026-12-15

## Master files

- `data/ca-all-groundtruth-20261215.json`
- `data/ca-all-groundtruth-20261215.sha256`

```text
dataset_status: frozen
reference_count: 191
content_sha256: 6c772cc2d64ce3bc42c1a7f10f3bff4b59fb617309e00f11c0aff4a9ae4733b1
```

## Distribution

```text
STOCK_SPLIT_REVERSE       20
BUYBACK_OR_TENDER         20
DEMERGER_OR_SPIN_OFF      10
SPECIAL_CASH_DIVIDEND     20
STOCK_OR_BONUS_DIVIDEND   20
MERGER_AND_ACQUISITION    20
RIGHTS_ISSUE              10
DELISTING                 10
TRADING_SUSPENSION        10
RETURN_OF_CAPITAL         10
REGULAR_CASH_DIVIDEND     41
TOTAL                    191
```

## Composition

- 150 newly collected, source-checked CA references.
- 41 legacy `REGULAR_CASH_DIVIDEND` references imported in full at the user's instruction; no 20-item filter applied.
- 150 + 41 = 191.

## Type-specific caveats

- `RETURN_OF_CAPITAL` uses SEC-filed tax-character notices (`subtype=tax_character_notice`), not new cash distribution declarations.
- `TRADING_SUSPENSION` uses SEC Section 12(k) temporary suspension orders; each has a ticker, reason, and suspension start/end date.
- `DELISTING` includes events where one listing venue is exited while a primary listing remains (SSRM ASX, INDV LSE).
- `REGULAR_CASH_DIVIDEND` is imported legacy ground truth; these 41 references are not newly source-pinned and include the known `ex_date` coverage gap.
- Several rare-type references remain `partial_not_disclosed` where first announcements did not set all dates/terms; missing values are explicit and were not fabricated.

## Source policy

All new references were collected from official SEC filings/orders or issuer documents filed with the SEC. No agent outputs were used.
