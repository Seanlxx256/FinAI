# Canada cash-dividend runner — 18 evaluated issuers (2026-12-16)

- Task input: ticker + announcement_date (GT draft date); discovery window −14/+60d.
- Sources: T1 SEC 6-K/8-K (with TSX→US ticker overrides), T2 TMX quote, T3 Q4 when available.
- Hybrid LLM verification: gpt-4.1-mini default, gpt-6.1-sol escalation; rules-only=False.
- **Core PASS (amount/record/pay): 18/18** · all-fields PASS (incl announcement/ex): 18/18
- Avg duration: 10.7s · calls: 19 · tokens: 66775 · cost: $0.0478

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
| BCE | PASS | PASS | — | 0.4375 / 2026-12-15 / 2027-01-15 / 2026-11-05 | gpt-4.1-mini | 10.8s |
| BMO | PASS | PASS | — | 1.77 / 2027-01-27 / 2027-02-26 / 2026-12-02 | gpt-4.1-mini | 11.5s |
| BNS | PASS | PASS | — | 1.14 / 2027-01-05 / 2027-01-27 / 2026-12-08 | gpt-4.1-mini | 10.9s |
| CM | PASS | PASS | — | 1.27 / 2026-12-29 / 2027-01-28 / 2026-12-03 | gpt-4.1-mini | 13.8s |
| CNQ | PASS | PASS | — | 0.625 / 2026-12-15 / 2027-01-05 / 2026-11-05 | gpt-4.1-mini | 9.0s |
| CNR | PASS | PASS | — | 0.915 / 2026-12-09 / 2026-12-30 / 2026-10-30 | gpt-4.1-mini | 11.1s |
| CP | PASS | PASS | — | 0.268 / 2026-12-31 / 2027-01-25 / 2026-10-28 | gpt-4.1-mini | 10.7s |
| CVE | PASS | PASS | — | 0.22 / 2026-12-15 / 2026-12-31 / 2026-11-04 | gpt-4.1-mini | 8.8s |
| EMA | PASS | PASS | — | 0.74 / 2026-10-30 / 2026-11-13 / 2026-10-13 | gpt-4.1-mini | 9.7s |
| ENB | PASS | PASS | — | 1.0 / 2027-02-16 / 2027-03-01 / 2026-12-02 | gpt-4.1-mini | 8.2s |
| FTS | PASS | PASS | — | 0.665 / 2027-02-16 / 2027-03-01 / 2026-12-03 | gpt-4.1-mini | 9.6s |
| MFC | PASS | PASS | — | 0.485 / 2026-11-20 / 2026-12-21 / 2026-11-04 | gpt-4.1-mini+gpt-6.1-sol | 24.6s |
| PPL | PASS | PASS | — | 0.735 / 2026-12-15 / 2026-12-31 / 2026-11-05 | gpt-4.1-mini | 8.4s |
| SU | PASS | PASS | — | 0.66 / 2026-12-03 / 2026-12-24 / 2026-11-03 | gpt-4.1-mini | 9.1s |
| T | PASS | PASS | — | 0.1875 / 2026-12-11 / 2027-01-04 / 2026-11-05 | gpt-4.1-mini | 8.2s |
| TD | PASS | PASS | — | 1.16 / 2027-01-08 / 2027-01-31 / 2026-12-03 | gpt-4.1-mini | 8.5s |
| TRP | PASS | PASS | — | 0.8775 / 2026-12-31 / 2027-01-29 / 2026-11-05 | gpt-4.1-mini | 9.9s |
| WCN | PASS | PASS | — | 0.385 / 2026-11-05 / 2026-11-19 / 2026-10-21 | gpt-4.1-mini | 9.2s |

## Notes
- Blocked/not-evaluated: RY (PDF-only dividend exhibit), ATD (no SEC CIK; SEDAR+/IR/TMX only).
- TMX `exDividendDate` equals record date in this dataset; `ex_date` reported from TMX only when issuer release states it.

## Webapp integration (R6)
- `webapp/build_data.py` now builds 20 CA rows from `reports/canada-runner-results.jsonl` (18 verified, 2 blocked RY/ATD)
  + evidence/TMX from runner; `summary.canada` exposed; overall 71/80 (US div 36/40 + US non-div 17/20 + CA 18/18).
- Hero/KPIs include Canada; `run-meta` and `generated_from` updated; `check_webapp_fresh.py` watches the Canada runner file.
- Full dataset rows: 80 (US 60 + CA 20); Node export tests + Python tests pass; webapp rebuilt (`data/webapp-run.json` remains `/tmp/full40_auto`).
