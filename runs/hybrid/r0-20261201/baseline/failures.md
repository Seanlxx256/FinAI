# P0 failure taxonomy - real cases

Route `v1-playbook` - 23 real cases - probe `p0-observational`.

A BLOCKED verdict is not automatically a defect. Without human sign-off the
appropriateness of every block stays unlabelled.

## Primary cause

| Primary cause | Cases |
|---|---|
| none_verified | 12 |
| discovery | 9 |
| market_rule | 1 |
| evidence_conflict | 1 |

## Cases touching each stage (primary or secondary)

| Stage | Cases |
|---|---|
| identity | 0 |
| access | 0 |
| discovery | 9 |
| content_quality | 4 |
| parse | 0 |
| extraction | 0 |
| event_match | 11 |
| evidence_conflict | 1 |
| as_of | 0 |
| market_rule | 14 |

## Content signals observed in the immutable snapshots

| Signal | Documents |
|---|---|
| template_shell | 6 |
| js_shell | 2 |

## Per case

| Case | Status | Primary | Secondary | Missing fields |
|---|---|---|---|---|
| AAPL-2026-11-12 | VERIFIED | - | market_rule | - |
| MSFT-2026-11-19 | VERIFIED | - | market_rule | - |
| KO-2026-09-15 | VERIFIED | - | market_rule | - |
| JNJ-2026-11-24 | BLOCKED | discovery | event_match | distribution_amount, currency, ex_date, record_date, pay_date |
| PG-2026-10-23 | BLOCKED | discovery | - | distribution_amount, currency, ex_date, record_date, pay_date |
| O-2026-10-30 | BLOCKED | discovery | event_match | distribution_amount, currency, ex_date, record_date, pay_date |
| MAIN-2026-11-06 | BLOCKED | discovery | event_match | distribution_amount, currency, ex_date, record_date, pay_date |
| VZ-2026-10-09 | BLOCKED | discovery | - | distribution_amount, currency, ex_date, record_date, pay_date |
| PEP-2026-09-04 | BLOCKED | discovery | content_quality, event_match | ex_date, record_date, pay_date |
| XOM-2026-11-16 | VERIFIED | - | market_rule | - |
| HD-2026-09-03 | VERIFIED | - | event_match, market_rule | - |
| IBM-2026-11-10 | VERIFIED | - | market_rule | - |
| AVGO-2026-09-21 | VERIFIED | - | market_rule | - |
| CSCO-2026-10-02 | VERIFIED | - | market_rule | - |
| ADP-2026-09-11 | BLOCKED | discovery | content_quality, event_match | ex_date, record_date, pay_date |
| AFL-2026-11-18 | VERIFIED | - | market_rule | - |
| DUK-2026-11-13 | BLOCKED | market_rule | content_quality | - |
| EMR-2026-11-13 | VERIFIED | - | event_match, market_rule | - |
| HSY-2026-11-16 | BLOCKED | discovery | event_match | distribution_amount, currency, ex_date, record_date, pay_date |
| ITW-2026-09-30 | BLOCKED | discovery | content_quality, event_match | ex_date, record_date, pay_date |
| NUE-2026-09-30 | VERIFIED | - | event_match, market_rule | - |
| PAYX-2026-10-26 | VERIFIED | - | event_match, market_rule | - |
| SYY-2026-10-02 | BLOCKED | evidence_conflict | market_rule | - |

## Limits

- counts describe where the pipeline stopped, not how often it was wrong
- no human labels exist, so precision/recall cannot be computed here
- the 23 real cases were all exposed to rule tuning; they are regression, not holdout
