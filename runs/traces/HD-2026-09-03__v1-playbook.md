# Task 1 walkthrough: HD-2026-09-03

Route `v1-playbook` · final status **VERIFIED** · split `holdout` · category `normal`

## 1. Original Input & Claim
- Security: HD / CIK 0000354950 (ticker->CIK via SEC company_tickers.json)
- as-of: 2026-11-28
- Claim source: https://stockanalysis.com/stocks/hd/dividend/ (VENDOR, role CLAIM_ONLY_NEVER_EVIDENCE)
- Claim snapshot sha256: `1beb1f7e7ea427e7a22700cb326e957c9a3c81265a3680b6f7e5e3b711a4f5d2`

| Field | Claimed |
|---|---|
| ex_date | 2026-09-03 |
| distribution_amount | 2.330 |
| currency | USD |
| record_date | 2026-09-03 |
| pay_date | 2026-09-17 |

Vendor verbatim row: `{"ex_date": "2026-09-03", "distribution_amount": "2.330", "distribution_amount_raw": "2.330", "currency": "USD", "record_date": "2026-09-03", "pay_date": "2026-09-17"}`

## 2. Route & Retrieved Documents
19 retrieval attempts, 11 documents retrieved.

| # | Step | Outcome | URL |
|---|---|---|---|
| 1 | nasdaq_alert_lookup | SKIPPED_DEAD_END | https://api.nasdaq.com/api/quote/hd/dividends?assetclass=stocks |
| 2 | sec_submissions | CACHED | https://data.sec.gov/submissions/CIK0000354950.json |
| 3 | sec_filing_index | CACHED | https://www.sec.gov/Archives/edgar/data/354950/000162828026058715/index.json |
| 4 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/354950/000162828026058715/hd-20260802.htm |
| 5 | sec_filing_index | CACHED | https://www.sec.gov/Archives/edgar/data/354950/000035495026000148/index.json |
| 6 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/354950/000035495026000148/hd-20260820.htm |
| 7 | sec_filing_index | CACHED | https://www.sec.gov/Archives/edgar/data/354950/000035495026000145/index.json |
| 8 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/354950/000035495026000145/hd_exhibit991x08022026.htm |
| 9 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/354950/000035495026000145/hd-20260818.htm |
| 10 | sec_filing_index | CACHED | https://www.sec.gov/Archives/edgar/data/354950/000035495026000141/index.json |
| 11 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/354950/000035495026000141/exhibit991august2026.htm |
| 12 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/354950/000035495026000141/hd-20260811.htm |
| 13 | sec_window_widened | OK | — |
| 14 | sec_filing_index | CACHED | https://www.sec.gov/Archives/edgar/data/354950/000162828026038247/index.json |
| 15 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/354950/000162828026038247/hd-20260503.htm |
| 16 | issuer_home | CACHED | https://ir.homedepot.com/ |
| 17 | issuer_link | CACHED | https://ir.homedepot.com/stock-information/dividend-history |
| 18 | sec_xbrl_concept | CACHED | https://data.sec.gov/api/xbrl/companyconcept/CIK0000354950/us-gaap/CommonStockDividendsPerShareDeclared.json |
| 19 | xbrl_probe | NO_FIELD_EVIDENCE | https://data.sec.gov/api/xbrl/companyconcept/CIK0000354950/us-gaap/CommonStockDividendsPerShareDeclared.json |

## 3. Supporting Evidence
| Field | Value | Method | Source | Extractor | Quotation |
|---|---|---|---|---|---|
| ex_date | 2026-09-03 | QUOTATION | ISSUER | table_date_v1 | 08/20/26 09/03/26 09/03/26 09/17/26 $2.330000 Cash, quarterly |
| record_date | 2026-09-03 | QUOTATION | ISSUER | table_date_v1 | 08/20/26 09/03/26 09/03/26 09/17/26 $2.330000 Cash, quarterly |
| pay_date | 2026-09-17 | QUOTATION | ISSUER | table_date_v1 | 08/20/26 09/03/26 09/03/26 09/17/26 $2.330000 Cash, quarterly |
| distribution_amount | 2.330000 | QUOTATION | ISSUER | table_amount_v1 | 08/20/26 09/03/26 09/03/26 09/17/26 $2.330000 Cash, quarterly |
| currency | USD | DERIVATION | ISSUER | currency_symbol_derived_v1 | 08/20/26 09/03/26 09/03/26 09/17/26 $2.330000 Cash, quarterly |

- `ex_date` → https://ir.homedepot.com/stock-information/dividend-history (span [1683, 1744], published_at None)
- `record_date` → https://ir.homedepot.com/stock-information/dividend-history (span [1683, 1744], published_at None)
- `pay_date` → https://ir.homedepot.com/stock-information/dividend-history (span [1683, 1744], published_at None)
- `distribution_amount` → https://ir.homedepot.com/stock-information/dividend-history (span [1683, 1744], published_at None)
- `currency` → https://ir.homedepot.com/stock-information/dividend-history (span [1683, 1744], published_at None)

## 4. Validation Checks
| Layer | Check | Result | Detail |
|---|---|---|---|
| IDENTITY | security_identity | PASS | ticker->CIK via SEC company_tickers.json |
| TEMPORAL | as_of_cutoff | PASS | 0 doc(s) published after as-of; 3 usable |
| TEMPORAL | temporal_availability | PASS | 0 undated doc(s) cannot be shown to exist at as-of |
| IDENTITY | event_identity | PASS | 1 matched / 2 unmatched; anchored on record/pay dates only, never on the claimed amount |
| FIELD | ex_date_provenance | PASS | EXPLICIT = quoted by a source; RULE_DERIVED = settlement convention applied to a quoted record date |
| CORROBORATION | source_independence | PASS | case level L1_SINGLE; L2_ECHO means one document seen twice, not two sources |
| SEMANTIC | date_role_semantics | PASS |  |
| SHAPE | event_shape_supported | PASS | declaration matches the five-field cash contract |
| IDENTITY | security_class | PASS | no declaration names a preferred, depositary or non-A class security |
| FINALITY | event_type_finality | PASS | claim event_type=CASH_DISTRIBUTION |
| FIELD | field_evidence_match | PASS | distribution_amount=SUPPORTED; currency=DERIVED; ex_date=SUPPORTED; record_date=SUPPORTED; pay_date=SUPPORTED |
| SCHEMA | schema_required_fields | PASS | US-DIST five-field contract; AF-critical = distribution_amount, currency, ex_date |

Excluded: event identity unmatched: `[{"url": "https://www.sec.gov/Archives/edgar/data/354950/000162828026058715/hd-20260802.htm", "why": "no shared date anchor"}, {"url": "https://www.sec.gov/Archives/edgar/data/354950/000162828026038247/hd-20260503.htm", "why": "no shared date anchor"}]`

## 5. Final Output
Status **VERIFIED**, reason codes: ALL_FIELDS_EVIDENCED

| Field | Claimed | Found | Status | AF-critical |
|---|---|---|---|---|
| distribution_amount | 2.330 | 2.330000 | SUPPORTED | yes |
| currency | USD | USD | DERIVED | yes |
| ex_date | 2026-09-03 | 2026-09-03 | SUPPORTED | yes |
| record_date | 2026-09-03 | 2026-09-03 | SUPPORTED | no |
| pay_date | 2026-09-17 | 2026-09-17 | SUPPORTED | no |

Downstream impact: the claimed and evidenced amounts agree, or are not comparable; no AF deviation.

Ground truth: expected VERIFIED, label source `pending_review`(not reviewed)
