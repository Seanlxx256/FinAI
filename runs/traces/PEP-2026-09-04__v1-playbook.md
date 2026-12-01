# Task 1 walkthrough: PEP-2026-09-04

Route `v1-playbook` · final status **BLOCKED** · split `holdout` · category `normal`

## 1. Original Input & Claim
- Security: PEP / CIK 0000077476 (ticker->CIK via SEC company_tickers.json)
- as-of: 2026-11-28
- Claim source: https://stockanalysis.com/stocks/pep/dividend/ (VENDOR, role CLAIM_ONLY_NEVER_EVIDENCE)
- Claim snapshot sha256: `cb72b3a6ba342f5b2218d1b1eb594268f6cf4611f4cd998b5cd4088eeeabe831`

| Field | Claimed |
|---|---|
| ex_date | 2026-09-04 |
| distribution_amount | 1.480 |
| currency | USD |
| record_date | 2026-09-04 |
| pay_date | 2026-09-30 |

Vendor verbatim row: `{"ex_date": "2026-09-04", "distribution_amount": "1.480", "distribution_amount_raw": "1.480", "currency": "USD", "record_date": "2026-09-04", "pay_date": "2026-09-30"}`

## 2. Route & Retrieved Documents
16 retrieval attempts, 11 documents retrieved.

| # | Step | Outcome | URL |
|---|---|---|---|
| 1 | nasdaq_alert_lookup | SKIPPED_DEAD_END | https://api.nasdaq.com/api/quote/pep/dividends?assetclass=stocks |
| 2 | sec_submissions | CACHED | https://data.sec.gov/submissions/CIK0000077476.json |
| 3 | sec_filing_index | CACHED | https://www.sec.gov/Archives/edgar/data/77476/000007747626000037/index.json |
| 4 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/77476/000007747626000037/q220268-kxexhibit991.htm |
| 5 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/77476/000007747626000037/pep-20260709.htm |
| 6 | sec_filing_index | CACHED | https://www.sec.gov/Archives/edgar/data/77476/000007747626000035/index.json |
| 7 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/77476/000007747626000035/pep-20260613.htm |
| 8 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/77476/000007747626000035/exhibit15-q22026.htm |
| 9 | sec_window_widened | OK | — |
| 10 | sec_filing_index | CACHED | https://www.sec.gov/Archives/edgar/data/77476/000007747626000042/index.json |
| 11 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/77476/000007747626000042/pep-20260917.htm |
| 12 | issuer_home | CACHED | https://investors.pepsico.com/ |
| 13 | issuer_link | CACHED | https://www.pepsico.com/investors/dividend-information |
| 14 | issuer_link | CACHED | https://www.pepsico.com/en/newsroom |
| 15 | sec_xbrl_concept | CACHED | https://data.sec.gov/api/xbrl/companyconcept/CIK0000077476/us-gaap/CommonStockDividendsPerShareDeclared.json |
| 16 | xbrl_probe | OK | https://data.sec.gov/api/xbrl/companyconcept/CIK0000077476/us-gaap/CommonStockDividendsPerShareDeclared.json |

## 3. Supporting Evidence
| Field | Value | Method | Source | Extractor | Quotation |
|---|---|---|---|---|---|
| distribution_amount | 1.48 | QUOTATION | REGULATOR | amount_xbrl_fact_v1 | CommonStockDividendsPerShareDeclared = 1.48 USD/shares for the period 2026-06-14 to 2026-09-05, reported on fo… |
| currency | USD | QUOTATION | REGULATOR | currency_xbrl_unit_v1 | CommonStockDividendsPerShareDeclared = 1.48 USD/shares for the period 2026-06-14 to 2026-09-05, reported on fo… |

- `distribution_amount` → https://data.sec.gov/api/xbrl/companyconcept/CIK0000077476/us-gaap/CommonStockDividendsPerShareDeclared.json (span [0, 167], published_at 2026-10-08)
- `currency` → https://data.sec.gov/api/xbrl/companyconcept/CIK0000077476/us-gaap/CommonStockDividendsPerShareDeclared.json (span [0, 167], published_at 2026-10-08)

## 4. Validation Checks
| Layer | Check | Result | Detail |
|---|---|---|---|
| IDENTITY | security_identity | PASS | ticker->CIK via SEC company_tickers.json |
| TEMPORAL | as_of_cutoff | PASS | 0 doc(s) published after as-of; 1 usable |
| TEMPORAL | temporal_availability | PASS | 0 undated doc(s) cannot be shown to exist at as-of |
| IDENTITY | event_identity | FAIL | 0 matched / 0 unmatched; anchored on record/pay dates only, never on the claimed amount |
| FIELD | ex_date_provenance | FAIL | EXPLICIT = quoted by a source; RULE_DERIVED = settlement convention applied to a quoted record date |
| CORROBORATION | source_independence | PASS | case level L0_NONE; L2_ECHO means one document seen twice, not two sources |
| SEMANTIC | date_role_semantics | PASS |  |
| SHAPE | event_shape_supported | PASS | declaration matches the five-field cash contract |
| IDENTITY | security_class | PASS | no declaration names a preferred, depositary or non-A class security |
| FINALITY | event_type_finality | PASS | claim event_type=CASH_DISTRIBUTION |
| FIELD | field_evidence_match | PASS | distribution_amount=SUPPORTED; currency=SUPPORTED; ex_date=MISSING; record_date=MISSING; pay_date=MISSING |
| SCHEMA | schema_required_fields | PASS | US-DIST five-field contract; AF-critical = distribution_amount, currency, ex_date |

## 5. Final Output
Status **BLOCKED**, reason codes: EVENT_IDENTITY_UNMATCHED, FIELD_MISSING, NON_CRITICAL_MISSING

| Field | Claimed | Found | Status | AF-critical |
|---|---|---|---|---|
| distribution_amount | 1.480 | 1.48 | SUPPORTED | yes |
| currency | USD | USD | SUPPORTED | yes |
| ex_date | 2026-09-04 | None | MISSING | yes |
| record_date | 2026-09-04 | None | MISSING | no |
| pay_date | 2026-09-30 | None | MISSING | no |

Downstream impact: the claimed and evidenced amounts agree, or are not comparable; no AF deviation.

Ground truth: expected VERIFIED, label source `pending_review`(not reviewed)
