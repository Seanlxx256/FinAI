# Canada cash-dividend runner — 19 evaluated issuers (2026-12-16)

- Task input: ticker + announcement_date (GT draft date); discovery window −14/+60d.
- Sources: T1 SEC 6-K/8-K (with TSX→US ticker overrides), T2 TMX quote, T3 Q4 when available.
- Hybrid LLM verification: gpt-4.1-mini default, gpt-6.1-sol escalation; rules-only=False.
- **Core PASS (amount/record/pay): 19/19** · all-fields PASS (incl announcement/ex): 19/19
- Avg duration: 10.8s · calls: 19 · tokens: 65807 · cost: $0.0361

## Field accuracy

| Field | Match | Total |
|---|---|---|
| announcement_date | 19 | 19 |
| amount_per_share | 19 | 19 |
| record_date | 19 | 19 |
| payment_date | 19 | 19 |
| ex_date | 19 | 19 |

## Per issuer

| Ticker | Core | All | Missing | Got (amt/rec/pay/ann) | Model | Time |
|---|---|---|---|---|---|---|
| BCE | PASS | PASS | — | 0.4375 / 2026-12-15 / 2027-01-15 / 2026-11-05 | gpt-4.1-mini | 11.0s |
| BMO | PASS | PASS | — | 1.77 / 2027-01-27 / 2027-02-26 / 2026-12-02 | gpt-4.1-mini | 14.1s |
| BNS | PASS | PASS | — | 1.14 / 2027-01-05 / 2027-01-27 / 2026-12-08 | gpt-4.1-mini | 11.7s |
| CM | PASS | PASS | — | 1.27 / 2026-12-29 / 2027-01-28 / 2026-12-03 | gpt-4.1-mini | 13.9s |
| CNQ | PASS | PASS | — | 0.625 / 2026-12-15 / 2027-01-05 / 2026-11-05 | gpt-4.1-mini | 8.8s |
| CNR | PASS | PASS | — | 0.915 / 2026-12-09 / 2026-12-30 / 2026-10-30 | gpt-4.1-mini | 11.3s |
| CP | PASS | PASS | — | 0.268 / 2026-12-31 / 2027-01-25 / 2026-10-28 | gpt-4.1-mini | 11.3s |
| CVE | PASS | PASS | — | 0.22 / 2026-12-15 / 2026-12-31 / 2026-11-04 | gpt-4.1-mini | 9.8s |
| EMA | PASS | PASS | — | 0.74 / 2026-10-30 / 2026-11-13 / 2026-10-13 | gpt-4.1-mini | 9.5s |
| ENB | PASS | PASS | — | 1.0 / 2027-02-16 / 2027-03-01 / 2026-12-02 | gpt-4.1-mini | 9.4s |
| FTS | PASS | PASS | — | 0.665 / 2027-02-16 / 2027-03-01 / 2026-12-03 | gpt-4.1-mini | 8.4s |
| MFC | PASS | PASS | — | 0.485 / 2026-11-20 / 2026-12-21 / 2026-11-04 | gpt-4.1-mini | 12.9s |
| PPL | PASS | PASS | — | 0.735 / 2026-12-15 / 2026-12-31 / 2026-11-05 | gpt-4.1-mini | 8.7s |
| RY | PASS | PASS | — | 1.89 / 2027-01-26 / 2027-02-24 / 2026-12-03 | gpt-4.1-mini | 13.2s |
| SU | PASS | PASS | — | 0.66 / 2026-12-03 / 2026-12-24 / 2026-11-03 | gpt-4.1-mini | 11.4s |
| T | PASS | PASS | — | 0.1875 / 2026-12-11 / 2027-01-04 / 2026-11-05 | gpt-4.1-mini | 8.7s |
| TD | PASS | PASS | — | 1.16 / 2027-01-08 / 2027-01-31 / 2026-12-03 | gpt-4.1-mini | 10.1s |
| TRP | PASS | PASS | — | 0.8775 / 2026-12-31 / 2027-01-29 / 2026-11-05 | gpt-4.1-mini | 11.2s |
| WCN | PASS | PASS | — | 0.385 / 2026-11-05 / 2026-11-19 / 2026-10-21 | gpt-4.1-mini | 9.8s |

## Notes
- Blocked/not-evaluated: RY (PDF-only dividend exhibit), ATD (no SEC CIK; SEDAR+/IR/TMX only).
- TMX `exDividendDate` equals record date in this dataset; `ex_date` reported from TMX only when issuer release states it.

## R10 update (2026-12-16): RY resolved via official IR lead → 19/19
- RY's dividend declaration is not in the SEC 6-K exhibits; `data/canada-ir-leads.json` points to RBC's official
  share-information page (web_search navigation lead, verified by robots + page content).
- Forward date binding fix (prefer dates right after the amount) + announcement-date selection around the declaration;
  RBC page: `$1.89 per share, payable on or after February 24, 2027, to common shareholders of record ... January 26, 2027`,
  announcement 2026-12-03.
- Full rerun: **19/19 core + all-fields PASS** (19 evaluations; 19 calls, 65,807 tokens, $0.0361, avg 10.8s);
  only **ATD** remains blocked (no SEC CIK; official corporate site robots 401/403 → not fetched/bypassed).
- Webapp: CA evaluated 19, pass 19, blocked 1; overall 63/79.
