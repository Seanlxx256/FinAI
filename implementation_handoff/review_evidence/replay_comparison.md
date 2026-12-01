# R0 / R1 / H1 comparison

Same replay corpus, same frozen playbooks, learning disabled.

| Variant | Cases | Release % | Coverage % | Real release % | Attempts mean | CPU median | CPU P95 |
|---|---|---|---|---|---|---|---|
| R0 | 91 | 27.47 | 62.64 | 52.17 | 14.71 | 185 | 538 |
| R1 | 91 | 27.47 | 62.64 | 52.17 | 15.19 | 451 | 1152 |
| H1 | 91 | 27.47 | 62.64 | 52.17 | 15.19 | 446 | 1095 |

Release rate is not accuracy. No human labels exist for the real cases.

## R1 vs R0

- verdict or coverage changed: 0
- BLOCKED -> released: 0
- released -> BLOCKED: 0
- retrieval behaviour changed (URLs or attempt count): 12

| Case | Attempts | URLs added | URLs removed | Status unchanged |
|---|---|---|---|---|
| PEP-2026-09-04 | 15 -> 15 | 1 | 1 | True |
| PEP-2026-09-04-AMT10 | 15 -> 15 | 1 | 1 | True |
| PEP-2026-09-04-PAYDATE | 15 -> 15 | 1 | 1 | True |
| PEP-2026-09-04-EXDATE7 | 17 -> 17 | 1 | 1 | True |
| PEP-2026-09-04-EXDATE21 | 15 -> 15 | 1 | 1 | True |
| PEP-2026-09-04-EXDATE40 | 18 -> 18 | 1 | 1 | True |
| PEP-2026-09-04-CCY | 15 -> 15 | 1 | 1 | True |
| PEP-2026-09-04-NOPAY | 15 -> 15 | 1 | 1 | True |
| PEP-2026-09-04-ASOF | 15 -> 15 | 1 | 1 | True |
| ADP-2026-09-11 | 15 -> 15 | 1 | 1 | True |
| PEP-2026-09-04-OPS | 15 -> 15 | 1 | 1 | True |
| ADP-2026-09-11-OPS | 15 -> 15 | 1 | 1 | True |

## H1 vs R0

- verdict or coverage changed: 0
- BLOCKED -> released: 0
- released -> BLOCKED: 0
- retrieval behaviour changed (URLs or attempt count): 12

| Case | Attempts | URLs added | URLs removed | Status unchanged |
|---|---|---|---|---|
| PEP-2026-09-04 | 15 -> 15 | 1 | 1 | True |
| PEP-2026-09-04-AMT10 | 15 -> 15 | 1 | 1 | True |
| PEP-2026-09-04-PAYDATE | 15 -> 15 | 1 | 1 | True |
| PEP-2026-09-04-EXDATE7 | 17 -> 17 | 1 | 1 | True |
| PEP-2026-09-04-EXDATE21 | 15 -> 15 | 1 | 1 | True |
| PEP-2026-09-04-EXDATE40 | 18 -> 18 | 1 | 1 | True |
| PEP-2026-09-04-CCY | 15 -> 15 | 1 | 1 | True |
| PEP-2026-09-04-NOPAY | 15 -> 15 | 1 | 1 | True |
| PEP-2026-09-04-ASOF | 15 -> 15 | 1 | 1 | True |
| ADP-2026-09-11 | 15 -> 15 | 1 | 1 | True |
| PEP-2026-09-04-OPS | 15 -> 15 | 1 | 1 | True |
| ADP-2026-09-11-OPS | 15 -> 15 | 1 | 1 | True |

## H1 AI path

- cases where the fallback would fire: 72 / 91
- real model calls: 0
- capability status: integration only; no provider credentials in this environment
- trigger reasons: {'multiple_amounts': 70, 'content_present_fields_missing': 34}
- skip reasons: {'skipped: review_offline': 72, 'rules_already_complete': 17, 'no_distribution_content_in_any_document': 2}

This is integration evidence, not a measurement of model quality.

