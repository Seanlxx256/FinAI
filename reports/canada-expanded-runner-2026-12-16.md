# Canada cash-dividend runner — 18 evaluated issuers (2026-12-16)

- Task input: ticker + announcement_date (GT draft date); discovery window −14/+60d.
- Sources: T1 SEC 6-K/8-K (with TSX→US ticker overrides), T2 TMX quote, T3 Q4 when available.
- Hybrid LLM verification: gpt-4.1-mini default, gpt-6.1-sol escalation; rules-only=True.
- **Core PASS (amount/record/pay): 18/18** · all-fields PASS (incl announcement/ex): 18/18
- Avg duration: 3.1s · calls: 0 · tokens: 0 · cost: $0

## Field accuracy

| Field | Match | Total |
|---|---|---|
| announcement_date | 18 | 18 |
| amount_per_share | 18 | 18 |
| record_date | 18 | 18 |
| payment_date | 18 | 18 |
| ex_date | 18 | 18 |

## Per issuer

| Ticker | Core | All | Missing | Got (amt/rec/pay/ann) | Model | Time |
|---|---|---|---|---|---|---|
| ABX | PASS | PASS | — | 0.175 / 2026-11-30 / 2026-12-15 / 2026-11-09 | rules-only | 3.2s |
| AEM | PASS | PASS | — | 0.45 / 2026-12-01 / 2026-12-15 / 2026-10-28 | rules-only | 2.9s |
| BAM | PASS | PASS | — | 0.5025 / 2026-11-30 / 2026-12-31 / 2026-11-06 | rules-only | 2.4s |
| BEPC | PASS | PASS | — | 0.392 / 2026-12-08 / 2026-12-21 / 2026-11-27 | rules-only | 2.4s |
| BN | PASS | PASS | — | 0.07 / 2026-12-16 / 2026-12-31 / 2026-11-12 | rules-only | 2.2s |
| CCO | PASS | PASS | — | 0.24 / 2026-11-30 / 2026-12-15 / 2026-10-30 | rules-only | 2.7s |
| GIB.A | PASS | PASS | — | 0.185 / 2026-11-27 / 2026-12-18 / 2026-11-11 | rules-only | 2.7s |
| GWO | PASS | PASS | — | 0.67 / 2026-12-03 / 2026-12-31 / 2026-11-04 | rules-only | 11.8s |
| IMO | PASS | PASS | — | 0.87 / 2026-12-03 / 2027-01-01 / 2026-10-30 | rules-only | 2.8s |
| NTR | PASS | PASS | — | 0.55 / 2026-12-31 / 2027-01-15 / 2026-11-04 | rules-only | 2.5s |
| OTEX | PASS | PASS | — | 0.28 / 2026-12-04 / 2026-12-18 / 2026-11-05 | rules-only | 2.9s |
| QSR | PASS | PASS | — | 0.65 / 2026-12-22 / 2027-01-05 / 2026-10-29 | rules-only | 2.8s |
| RCI.B | PASS | PASS | — | 0.5 / 2026-12-08 / 2027-01-05 / 2026-10-22 | rules-only | 2.9s |
| SLF | PASS | PASS | — | 1.0 / 2026-11-25 / 2026-12-31 / 2026-11-04 | rules-only | 3.3s |
| TFII | PASS | PASS | — | 0.5 / 2026-12-31 / 2027-01-15 / 2026-12-10 | rules-only | 2.6s |
| TOU | PASS | PASS | — | 0.525 / 2026-12-15 / 2026-12-31 / 2026-12-01 | rules-only | 1.1s |
| TRI | PASS | PASS | — | 0.655 / 2026-11-18 / 2026-12-10 / 2026-11-03 | rules-only | 2.9s |
| WPM | PASS | PASS | — | 0.195 / 2026-11-19 / 2026-12-03 / 2026-11-05 | rules-only | 2.5s |

## Notes
- Blocked/not-evaluated: RY (PDF-only dividend exhibit), ATD (no SEC CIK; SEDAR+/IR/TMX only).
- TMX `exDividendDate` equals record date in this dataset; `ex_date` reported from TMX only when issuer release states it.
