# Task 1 walkthrough: DUK-2026-11-13

Route `v1-playbook` · final status **BLOCKED** · split `fresh` · category `normal`

## 1. Original Input & Claim
- Security: DUK / CIK 0001326160 (ticker->CIK via SEC company_tickers.json)
- as-of: 2026-11-28
- Claim source: https://stockanalysis.com/stocks/duk/dividend/ (VENDOR, role CLAIM_ONLY_NEVER_EVIDENCE)
- Claim snapshot sha256: `8a1e2c6de62bab7a8e3308f504d1b90cb7fd49230715bdff10c0412cb39005d9`

| Field | Claimed |
|---|---|
| ex_date | 2026-11-13 |
| distribution_amount | 1.085 |
| currency | USD |
| record_date | 2026-11-13 |
| pay_date | 2026-12-16 |

Vendor verbatim row: `{"ex_date": "2026-11-13", "distribution_amount": "1.085", "distribution_amount_raw": "1.085", "currency": "USD", "record_date": "2026-11-13", "pay_date": "2026-12-16"}`

## 2. Route & Retrieved Documents
21 retrieval attempts, 13 documents retrieved.

| # | Step | Outcome | URL |
|---|---|---|---|
| 1 | nasdaq_alert_lookup | SKIPPED_DEAD_END | https://api.nasdaq.com/api/quote/duk/dividends?assetclass=stocks |
| 2 | sec_submissions | CACHED | https://data.sec.gov/submissions/CIK0001326160.json |
| 3 | sec_filing_index | CACHED | https://www.sec.gov/Archives/edgar/data/1326160/000110465926130154/index.json |
| 4 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/1326160/000110465926130154/tm2630241d1_ex99-1.htm |
| 5 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/1326160/000110465926130154/tm2630241d1_8k.htm |
| 6 | sec_filing_index | CACHED | https://www.sec.gov/Archives/edgar/data/1326160/000110465926128747/index.json |
| 7 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/1326160/000110465926128747/tm2629986d1_ex99-1.htm |
| 8 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/1326160/000110465926128747/tm2629986d1_ex99-2.htm |
| 9 | sec_filing_index | CACHED | https://www.sec.gov/Archives/edgar/data/1326160/000110465926124699/index.json |
| 10 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/1326160/000110465926124699/tm2629239d1_8k.htm |
| 11 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/1326160/000110465926124699/tm2629239d1_ex10-1.htm |
| 12 | sec_filing_index | CACHED | https://www.sec.gov/Archives/edgar/data/1326160/000132616026000051/index.json |
| 13 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/1326160/000132616026000051/duk-20260930.htm |
| 14 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/1326160/000132616026000051/duk-20260930x10qxexx3111.htm |
| 15 | sec_window_widened | OK | — |
| 16 | sec_filing_index | CACHED | https://www.sec.gov/Archives/edgar/data/1326160/000132616026000048/index.json |
| 17 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/1326160/000132616026000048/er-20260930xearningsreleas.htm |
| 18 | issuer_home | CACHED | https://investors.duke-energy.com/ |
| 19 | issuer_link | CACHED | https://investors.duke-energy.com/stock-info/dividend-history/default.aspx |
| 20 | sec_xbrl_concept | CACHED | https://data.sec.gov/api/xbrl/companyconcept/CIK0001326160/us-gaap/CommonStockDividendsPerShareDeclared.json |
| 21 | xbrl_probe | NO_FIELD_EVIDENCE | https://data.sec.gov/api/xbrl/companyconcept/CIK0001326160/us-gaap/CommonStockDividendsPerShareDeclared.json |

## 3. Supporting Evidence
| Field | Value | Method | Source | Extractor | Quotation |
|---|---|---|---|---|---|
| ex_date | 2026-11-13 | QUOTATION | ISSUER | table_date_v1 | 11/13/2026 11/13/2026 12/16/2026 $1.085 |
| record_date | 2026-11-13 | QUOTATION | ISSUER | table_date_v1 | 11/13/2026 11/13/2026 12/16/2026 $1.085 |
| pay_date | 2026-12-16 | QUOTATION | ISSUER | table_date_v1 | 11/13/2026 11/13/2026 12/16/2026 $1.085 |
| distribution_amount | 1.085 | QUOTATION | ISSUER | table_amount_v1 | 11/13/2026 11/13/2026 12/16/2026 $1.085 |
| currency | USD | DERIVATION | ISSUER | currency_symbol_derived_v1 | 11/13/2026 11/13/2026 12/16/2026 $1.085 |

- `ex_date` → https://investors.duke-energy.com/stock-info/dividend-history/default.aspx (span [1631, 1670], published_at None)
- `record_date` → https://investors.duke-energy.com/stock-info/dividend-history/default.aspx (span [1631, 1670], published_at None)
- `pay_date` → https://investors.duke-energy.com/stock-info/dividend-history/default.aspx (span [1631, 1670], published_at None)
- `distribution_amount` → https://investors.duke-energy.com/stock-info/dividend-history/default.aspx (span [1631, 1670], published_at None)
- `currency` → https://investors.duke-energy.com/stock-info/dividend-history/default.aspx (span [1631, 1670], published_at None)

## 4. Validation Checks
| Layer | Check | Result | Detail |
|---|---|---|---|
| IDENTITY | security_identity | PASS | ticker->CIK via SEC company_tickers.json |
| TEMPORAL | as_of_cutoff | PASS | 0 doc(s) published after as-of; 1 usable |
| TEMPORAL | temporal_availability | PASS | 0 undated doc(s) cannot be shown to exist at as-of |
| IDENTITY | event_identity | PASS | 1 matched / 0 unmatched; anchored on record/pay dates only, never on the claimed amount |
| FIELD | ex_date_provenance | PASS | EXPLICIT = quoted by a source; RULE_DERIVED = settlement convention applied to a quoted record date |
| CORROBORATION | source_independence | PASS | case level L1_SINGLE; L2_ECHO means one document seen twice, not two sources |
| SEMANTIC | date_role_semantics | PASS |  |
| SHAPE | event_shape_supported | PASS | declaration matches the five-field cash contract |
| IDENTITY | security_class | PASS | no declaration names a preferred, depositary or non-A class security |
| FINALITY | event_type_finality | FAIL | claim event_type=CASH_DISTRIBUTION |
| FIELD | field_evidence_match | PASS | distribution_amount=SUPPORTED; currency=DERIVED; ex_date=SUPPORTED; record_date=SUPPORTED; pay_date=SUPPORTED |
| SCHEMA | schema_required_fields | PASS | US-DIST five-field contract; AF-critical = distribution_amount, currency, ex_date |

## 5. Final Output
Status **BLOCKED**, reason codes: EVENT_TYPE_CONFLICT

| Field | Claimed | Found | Status | AF-critical |
|---|---|---|---|---|
| distribution_amount | 1.085 | 1.085 | SUPPORTED | yes |
| currency | USD | USD | DERIVED | yes |
| ex_date | 2026-11-13 | 2026-11-13 | SUPPORTED | yes |
| record_date | 2026-11-13 | 2026-11-13 | SUPPORTED | no |
| pay_date | 2026-12-16 | 2026-12-16 | SUPPORTED | no |

Downstream impact: the claimed and evidenced amounts agree, or are not comparable; no AF deviation.

Ground truth: expected VERIFIED, label source `pending_review`(not reviewed)
