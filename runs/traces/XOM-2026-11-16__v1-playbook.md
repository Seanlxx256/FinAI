# Task 1 walkthrough: XOM-2026-11-16

Route `v1-playbook` · final status **VERIFIED** · split `holdout` · category `normal`

## 1. Original Input & Claim
- Security: XOM / CIK 0002115436 (ticker->CIK via SEC company_tickers.json)
- as-of: 2026-11-28
- Claim source: https://stockanalysis.com/stocks/xom/dividend/ (VENDOR, role CLAIM_ONLY_NEVER_EVIDENCE)
- Claim snapshot sha256: `591b5c222325ebef9c3e6021cdfab45e0566a7425f69480cf0a43378c5d79fc1`

| Field | Claimed |
|---|---|
| ex_date | 2026-11-16 |
| distribution_amount | 1.070 |
| currency | USD |
| record_date | 2026-11-16 |
| pay_date | 2026-12-10 |

Vendor verbatim row: `{"ex_date": "2026-11-16", "distribution_amount": "1.070", "distribution_amount_raw": "1.070", "currency": "USD", "record_date": "2026-11-16", "pay_date": "2026-12-10"}`

## 2. Route & Retrieved Documents
15 retrieval attempts, 5 documents retrieved.

| # | Step | Outcome | URL |
|---|---|---|---|
| 1 | nasdaq_alert_lookup | SKIPPED_DEAD_END | https://api.nasdaq.com/api/quote/xom/dividends?assetclass=stocks |
| 2 | sec_submissions | CACHED | https://data.sec.gov/submissions/CIK0002115436.json |
| 3 | sec_filing_index | CACHED | https://www.sec.gov/Archives/edgar/data/2115436/000211543626000020/index.json |
| 4 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/2115436/000211543626000020/xom-20260930.htm |
| 5 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/2115436/000211543626000020/xomexhibit101009302026.htm |
| 6 | sec_filing_index | CACHED | https://www.sec.gov/Archives/edgar/data/2115436/000211543626000018/index.json |
| 7 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/2115436/000211543626000018/livef8k3q26991.htm |
| 8 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/2115436/000211543626000018/livef8k3q26992.htm |
| 9 | issuer_stage | SKIPPED_SUFFICIENT | — |
| 10 | sec_submissions | CACHED | https://data.sec.gov/submissions/CIK0002115436.json |
| 11 | sec_primary_document | CACHED | https://www.sec.gov/Archives/edgar/data/2115436/000211543626000020/xom-20260930.htm |
| 12 | corroboration_probe | NO_FIELD_EVIDENCE | https://www.sec.gov/Archives/edgar/data/2115436/000211543626000020/xom-20260930.htm |
| 13 | sec_xbrl_concept | NO_SNAPSHOT | https://data.sec.gov/api/xbrl/companyconcept/CIK0002115436/us-gaap/CommonStockDividendsPerShareDeclared.json |
| 14 | sec_xbrl_concept | CACHED | https://data.sec.gov/api/xbrl/companyconcept/CIK0002115436/us-gaap/CommonStockDividendsPerShareCashPaid.json |
| 15 | xbrl_probe | NO_FIELD_EVIDENCE | https://data.sec.gov/api/xbrl/companyconcept/CIK0002115436/us-gaap/CommonStockDividendsPerShareDeclared.json |

## 3. Supporting Evidence
| Field | Value | Method | Source | Extractor | Quotation |
|---|---|---|---|---|---|
| distribution_amount | 1.07 | QUOTATION | REGULATOR | amount_per_share_v1 | Declared a fourth-quarter dividend of $1.07 per share, payable on December 10, 2026, to shareholders of record… |
| currency | USD | DERIVATION | REGULATOR | currency_symbol_derived_v1 | Declared a fourth-quarter dividend of $1.07 per share, payable on December 10, 2026, to shareholders of record… |
| pay_date | 2026-12-10 | QUOTATION | REGULATOR | pay_payable_v1 | Declared a fourth-quarter dividend of $1.07 per share, payable on December 10, 2026, to shareholders of record… |
| record_date | 2026-11-16 | QUOTATION | REGULATOR | record_holders_v1 | Declared a fourth-quarter dividend of $1.07 per share, payable on December 10, 2026, to shareholders of record… |
| ex_date | 2026-11-16 | DERIVATION | REGULATOR | ex_date_from_record_date_v2 | Declared a fourth-quarter dividend of $1.07 per share, payable on December 10, 2026, to shareholders of record… |

- `distribution_amount` → https://www.sec.gov/Archives/edgar/data/2115436/000211543626000018/livef8k3q26991.htm (span [3308, 3335], published_at 2026-10-30)
- `currency` → https://www.sec.gov/Archives/edgar/data/2115436/000211543626000018/livef8k3q26991.htm (span [3308, 3335], published_at 2026-10-30)
- `pay_date` → https://www.sec.gov/Archives/edgar/data/2115436/000211543626000018/livef8k3q26991.htm (span [3337, 3365], published_at 2026-10-30)
- `record_date` → https://www.sec.gov/Archives/edgar/data/2115436/000211543626000018/livef8k3q26991.htm (span [3370, 3454], published_at 2026-10-30)
- `ex_date` → https://www.sec.gov/Archives/edgar/data/2115436/000211543626000018/livef8k3q26991.htm (span [3370, 3454], published_at 2026-10-30)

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
| FINALITY | event_type_finality | PASS | claim event_type=CASH_DISTRIBUTION |
| FIELD | field_evidence_match | PASS | distribution_amount=SUPPORTED; currency=DERIVED; ex_date=DERIVED; record_date=SUPPORTED; pay_date=SUPPORTED |
| SCHEMA | schema_required_fields | PASS | US-DIST five-field contract; AF-critical = distribution_amount, currency, ex_date |

## 5. Final Output
Status **VERIFIED**, reason codes: ALL_FIELDS_EVIDENCED

| Field | Claimed | Found | Status | AF-critical |
|---|---|---|---|---|
| distribution_amount | 1.070 | 1.07 | SUPPORTED | yes |
| currency | USD | USD | DERIVED | yes |
| ex_date | 2026-11-16 | 2026-11-16 | DERIVED | yes |
| record_date | 2026-11-16 | 2026-11-16 | SUPPORTED | no |
| pay_date | 2026-12-10 | 2026-12-10 | SUPPORTED | no |

Downstream impact: the claimed and evidenced amounts agree, or are not comparable; no AF deviation.

Ground truth: expected VERIFIED, label source `machine_attestation`(labelled)
