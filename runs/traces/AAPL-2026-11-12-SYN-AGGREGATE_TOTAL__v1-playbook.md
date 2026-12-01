# Task 1 walkthrough: AAPL-2026-11-12-SYN-AGGREGATE_TOTAL

Route `v1-playbook` · final status **BLOCKED** · split `dev` · category `synthetic_aggregate_total`

## 1. Original Input & Claim
- Security: AAPL / CIK 0000320193 (ticker->CIK via SEC company_tickers.json)
- as-of: 2026-11-28
- Claim source: https://stockanalysis.com/stocks/aapl/dividend/ (VENDOR, role CLAIM_ONLY_NEVER_EVIDENCE)
- Claim snapshot sha256: `bfeb46c53c91ff735da933cb1d2048cc9ba4b42b2417c9204fb6910c56baedf0`
- **Constructed perturbation**: `synthetic_second_source:aggregate_total` applied to AAPL-2026-11-12; the verbatim row below describes the base case, not this variant

| Field | Claimed |
|---|---|
| ex_date | 2026-11-12 |
| distribution_amount | 0.270 |
| currency | USD |
| record_date | 2026-11-12 |
| pay_date | 2026-11-16 |

Vendor verbatim row: `{"ex_date": "2026-11-12", "distribution_amount": "0.270", "distribution_amount_raw": "0.270", "currency": "USD", "record_date": "2026-11-12", "pay_date": "2026-11-16"}`

## 2. Route & Retrieved Documents
18 retrieval attempts, 9 documents retrieved.

| # | Step | Outcome | URL |
|---|---|---|---|
| 1 | nasdaq_alert_lookup | SKIPPED_DEAD_END | https://api.nasdaq.com/api/quote/aapl/dividends?assetclass=stocks |
| 2 | sec_submissions | CACHED | https://data.sec.gov/submissions/CIK0000320193.json |
| 3 | sec_filing_index | CACHED | https://www.sec.gov/Archives/edgar/data/320193/000114036126042798/index.json |
| 4 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/320193/000114036126042798/ef20085077_8k.htm |
| 5 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/320193/000114036126042798/ef20085077_ex1-1.htm |
| 6 | sec_filing_index | CACHED | https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/index.json |
| 7 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/aapl-20260926.htm |
| 8 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/a10-kexhibit101309262026.htm |
| 9 | sec_filing_index | CACHED | https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/index.json |
| 10 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm |
| 11 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/aapl-20261102.htm |
| 12 | issuer_stage | SKIPPED_SUFFICIENT | — |
| 13 | sec_submissions | CACHED | https://data.sec.gov/submissions/CIK0000320193.json |
| 14 | sec_primary_document | CACHED | https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/aapl-20260926.htm |
| 15 | corroboration_probe | OK | https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/aapl-20260926.htm |
| 16 | sec_xbrl_concept | CACHED | https://data.sec.gov/api/xbrl/companyconcept/CIK0000320193/us-gaap/CommonStockDividendsPerShareDeclared.json |
| 17 | xbrl_probe | NO_FIELD_EVIDENCE | https://data.sec.gov/api/xbrl/companyconcept/CIK0000320193/us-gaap/CommonStockDividendsPerShareDeclared.json |
| 18 | synthetic_second_source | OK | synthetic://AAPL-2026-11-12-SYN-AGGREGATE_TOTAL/aggregate_total |

## 3. Supporting Evidence
| Field | Value | Method | Source | Extractor | Quotation |
|---|---|---|---|---|---|
| distribution_amount | 0.27 | QUOTATION | REGULATOR | amount_per_share_v1 | Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reac… |
| currency | USD | DERIVATION | REGULATOR | currency_symbol_derived_v1 | Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reac… |
| pay_date | 2026-11-16 | QUOTATION | REGULATOR | pay_payable_v1 | The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on Novembe… |
| record_date | 2026-11-12 | QUOTATION | REGULATOR | record_holders_v1 | The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on Novembe… |
| distribution_amount | 270000.00 | QUOTATION | REGULATOR | amount_per_share_v1 | Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reac… |
| currency | USD | DERIVATION | REGULATOR | currency_symbol_derived_v1 | Thanks to our very high levels of customer satisfaction and loyalty, our installed base of active devices reac… |
| pay_date | 2026-11-16 | QUOTATION | REGULATOR | pay_payable_v1 | The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on Novembe… |
| record_date | 2026-11-12 | QUOTATION | REGULATOR | record_holders_v1 | The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on Novembe… |
| ex_date | 2026-11-12 | DERIVATION | REGULATOR | ex_date_from_record_date_v2 | The dividend is payable on November 16, 2026, to shareholders of record as of the close of business on Novembe… |

- `distribution_amount` → https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm (span [2006, 2033], published_at 2026-11-02)
- `currency` → https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm (span [2006, 2033], published_at 2026-11-02)
- `pay_date` → https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm (span [2081, 2109], published_at 2026-11-02)
- `record_date` → https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm (span [2114, 2185], published_at 2026-11-02)
- `distribution_amount` → synthetic://AAPL-2026-11-12-SYN-AGGREGATE_TOTAL/aggregate_total (span [2001, 2028], published_at 2026-11-02)
- `currency` → synthetic://AAPL-2026-11-12-SYN-AGGREGATE_TOTAL/aggregate_total (span [2001, 2028], published_at 2026-11-02)
- `pay_date` → synthetic://AAPL-2026-11-12-SYN-AGGREGATE_TOTAL/aggregate_total (span [2095, 2123], published_at 2026-11-02)
- `record_date` → synthetic://AAPL-2026-11-12-SYN-AGGREGATE_TOTAL/aggregate_total (span [2128, 2199], published_at 2026-11-02)
- `ex_date` → https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm (span [2114, 2185], published_at 2026-11-02)

## 4. Validation Checks
| Layer | Check | Result | Detail |
|---|---|---|---|
| IDENTITY | security_identity | PASS | ticker->CIK via SEC company_tickers.json |
| TEMPORAL | as_of_cutoff | PASS | 0 doc(s) published after as-of; 3 usable |
| TEMPORAL | temporal_availability | PASS | 0 undated doc(s) cannot be shown to exist at as-of |
| IDENTITY | event_identity | PASS | 2 matched / 0 unmatched; anchored on record/pay dates only, never on the claimed amount |
| FIELD | ex_date_provenance | PASS | EXPLICIT = quoted by a source; RULE_DERIVED = settlement convention applied to a quoted record date |
| CORROBORATION | source_independence | PASS | case level L1_SINGLE; L2_ECHO means one document seen twice, not two sources |
| SEMANTIC | date_role_semantics | PASS |  |
| SHAPE | event_shape_supported | PASS | declaration matches the five-field cash contract |
| IDENTITY | security_class | PASS | no declaration names a preferred, depositary or non-A class security |
| FINALITY | event_type_finality | PASS | claim event_type=CASH_DISTRIBUTION |
| FIELD | field_evidence_match | FAIL | distribution_amount=CONFLICT; currency=DERIVED; ex_date=DERIVED; record_date=SUPPORTED; pay_date=SUPPORTED |
| SCHEMA | schema_required_fields | PASS | US-DIST five-field contract; AF-critical = distribution_amount, currency, ex_date |

## 5. Final Output
Status **BLOCKED**, reason codes: UNIT_MISMATCH_UNRESOLVED, CONFLICTING_EVIDENCE

| Field | Claimed | Found | Status | AF-critical |
|---|---|---|---|---|
| distribution_amount | 0.270 | 0.27 | CONFLICT | yes |
| currency | USD | USD | DERIVED | yes |
| ex_date | 2026-11-12 | 2026-11-12 | DERIVED | yes |
| record_date | 2026-11-12 | 2026-11-12 | SUPPORTED | no |
| pay_date | 2026-11-16 | 2026-11-16 | SUPPORTED | no |

Downstream impact: the claimed and evidenced amounts agree, or are not comparable; no AF deviation.

Ground truth: expected BLOCKED, label source `constructed`(labelled)
