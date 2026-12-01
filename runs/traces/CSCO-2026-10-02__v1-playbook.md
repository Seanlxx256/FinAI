# Task 1 walkthrough: CSCO-2026-10-02

Route `v1-playbook` · final status **VERIFIED** · split `holdout` · category `normal`

## 1. Original Input & Claim
- Security: CSCO / CIK 0000858877 (ticker->CIK via SEC company_tickers.json)
- as-of: 2026-11-28
- Claim source: https://stockanalysis.com/stocks/csco/dividend/ (VENDOR, role CLAIM_ONLY_NEVER_EVIDENCE)
- Claim snapshot sha256: `b1fb2f99de99c6a0c6d1ccdc33df535cde8fda7bec4069a5b4d32256abcf1cca`

| Field | Claimed |
|---|---|
| ex_date | 2026-10-02 |
| distribution_amount | 0.420 |
| currency | USD |
| record_date | 2026-10-02 |
| pay_date | 2026-10-21 |

Vendor verbatim row: `{"ex_date": "2026-10-02", "distribution_amount": "0.420", "distribution_amount_raw": "0.420", "currency": "USD", "record_date": "2026-10-02", "pay_date": "2026-10-21"}`

## 2. Route & Retrieved Documents
10 retrieval attempts, 5 documents retrieved.

| # | Step | Outcome | URL |
|---|---|---|---|
| 1 | nasdaq_alert_lookup | SKIPPED_DEAD_END | https://api.nasdaq.com/api/quote/csco/dividends?assetclass=stocks |
| 2 | sec_submissions | CACHED | https://data.sec.gov/submissions/CIK0000858877.json |
| 3 | sec_filing_index | CACHED | https://www.sec.gov/Archives/edgar/data/858877/000085887726000156/index.json |
| 4 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/858877/000085887726000156/csco-20261007.htm |
| 5 | sec_filing_index | CACHED | https://www.sec.gov/Archives/edgar/data/858877/000085887726000132/index.json |
| 6 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/858877/000085887726000132/csco-20260725.htm |
| 7 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/858877/000085887726000132/exh101ciscosip2005.htm |
| 8 | issuer_stage | SKIPPED_SUFFICIENT | — |
| 9 | sec_xbrl_concept | CACHED | https://data.sec.gov/api/xbrl/companyconcept/CIK0000858877/us-gaap/CommonStockDividendsPerShareDeclared.json |
| 10 | xbrl_probe | OK | https://data.sec.gov/api/xbrl/companyconcept/CIK0000858877/us-gaap/CommonStockDividendsPerShareDeclared.json |

## 3. Supporting Evidence
| Field | Value | Method | Source | Extractor | Quotation |
|---|---|---|---|---|---|
| distribution_amount | 0.42 | QUOTATION | REGULATOR | amount_per_share_v1 | Years Ended Per Share Amount Shares Weighted-Average Price per Share Amount Amount July 25, 2026 $ 1.66 $ 6,55… |
| currency | USD | DERIVATION | REGULATOR | currency_symbol_derived_v1 | Years Ended Per Share Amount Shares Weighted-Average Price per Share Amount Amount July 25, 2026 $ 1.66 $ 6,55… |
| pay_date | 2026-10-21 | QUOTATION | REGULATOR | pay_payable_v1 | ted-Average Price per Share Amount Amount July 25, 2026 $ 1.66 $ 6,553 76 $ 80.26 $ 6,106 $ 12,659 July 26, 20… |
| record_date | 2026-10-02 | QUOTATION | REGULATOR | record_holders_v1 | t Amount July 25, 2026 $ 1.66 $ 6,553 76 $ 80.26 $ 6,106 $ 12,659 July 26, 2025 $ 1.62 $ 6,437 105 $ 56.53 $ 5… |
| distribution_amount | 0.42 | QUOTATION | REGULATOR | amount_xbrl_fact_v1 | CommonStockDividendsPerShareDeclared = 0.42 USD/shares for the period 2026-07-26 to 2026-10-24, reported on fo… |
| currency | USD | QUOTATION | REGULATOR | currency_xbrl_unit_v1 | CommonStockDividendsPerShareDeclared = 0.42 USD/shares for the period 2026-07-26 to 2026-10-24, reported on fo… |
| ex_date | 2026-10-02 | DERIVATION | REGULATOR | ex_date_from_record_date_v2 | t Amount July 25, 2026 $ 1.66 $ 6,553 76 $ 80.26 $ 6,106 $ 12,659 July 26, 2025 $ 1.62 $ 6,437 105 $ 56.53 $ 5… |

- `distribution_amount` → https://www.sec.gov/Archives/edgar/data/858877/000085887726000132/csco-20260725.htm (span [252447, 252481], published_at 2026-09-02)
- `currency` → https://www.sec.gov/Archives/edgar/data/858877/000085887726000132/csco-20260725.htm (span [252447, 252481], published_at 2026-09-02)
- `pay_date` → https://www.sec.gov/Archives/edgar/data/858877/000085887726000132/csco-20260725.htm (span [252488, 252512], published_at 2026-09-02)
- `record_date` → https://www.sec.gov/Archives/edgar/data/858877/000085887726000132/csco-20260725.htm (span [252521, 252590], published_at 2026-09-02)
- `distribution_amount` → https://data.sec.gov/api/xbrl/companyconcept/CIK0000858877/us-gaap/CommonStockDividendsPerShareDeclared.json (span [0, 167], published_at 2026-11-17)
- `currency` → https://data.sec.gov/api/xbrl/companyconcept/CIK0000858877/us-gaap/CommonStockDividendsPerShareDeclared.json (span [0, 167], published_at 2026-11-17)
- `ex_date` → https://www.sec.gov/Archives/edgar/data/858877/000085887726000132/csco-20260725.htm (span [252521, 252590], published_at 2026-09-02)

## 4. Validation Checks
| Layer | Check | Result | Detail |
|---|---|---|---|
| IDENTITY | security_identity | PASS | ticker->CIK via SEC company_tickers.json |
| TEMPORAL | as_of_cutoff | PASS | 0 doc(s) published after as-of; 2 usable |
| TEMPORAL | temporal_availability | PASS | 0 undated doc(s) cannot be shown to exist at as-of |
| IDENTITY | event_identity | PASS | 1 matched / 0 unmatched; anchored on record/pay dates only, never on the claimed amount |
| FIELD | ex_date_provenance | PASS | EXPLICIT = quoted by a source; RULE_DERIVED = settlement convention applied to a quoted record date |
| CORROBORATION | source_independence | PASS | case level L1_SINGLE; L2_ECHO means one document seen twice, not two sources |
| SEMANTIC | date_role_semantics | PASS |  |
| SHAPE | event_shape_supported | PASS | declaration matches the five-field cash contract |
| IDENTITY | security_class | PASS | no declaration names a preferred, depositary or non-A class security |
| FINALITY | event_type_finality | PASS | claim event_type=CASH_DISTRIBUTION |
| FIELD | field_evidence_match | PASS | distribution_amount=SUPPORTED; currency=SUPPORTED; ex_date=DERIVED; record_date=SUPPORTED; pay_date=SUPPORTED |
| SCHEMA | schema_required_fields | PASS | US-DIST five-field contract; AF-critical = distribution_amount, currency, ex_date |

## 5. Final Output
Status **VERIFIED**, reason codes: ALL_FIELDS_EVIDENCED

| Field | Claimed | Found | Status | AF-critical |
|---|---|---|---|---|
| distribution_amount | 0.420 | 0.42 | SUPPORTED | yes |
| currency | USD | USD | SUPPORTED | yes |
| ex_date | 2026-10-02 | 2026-10-02 | DERIVED | yes |
| record_date | 2026-10-02 | 2026-10-02 | SUPPORTED | no |
| pay_date | 2026-10-21 | 2026-10-21 | SUPPORTED | no |

Downstream impact: the claimed and evidenced amounts agree, or are not comparable; no AF deviation.

Ground truth: expected VERIFIED, label source `machine_attestation`(labelled)
