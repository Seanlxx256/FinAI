# Task 1 walkthrough: JNJ-2026-11-24

Route `v1-playbook` · final status **BLOCKED** · split `dev` · category `normal`

## 1. Original Input & Claim
- Security: JNJ / CIK 0000200406 (ticker->CIK via SEC company_tickers.json)
- as-of: 2026-11-28
- Claim source: https://stockanalysis.com/stocks/jnj/dividend/ (VENDOR, role CLAIM_ONLY_NEVER_EVIDENCE)
- Claim snapshot sha256: `65352c81eb55783bd2d9fe4c9cd9836c357f7ad747acf88f4c01ca084a3ebe93`

| Field | Claimed |
|---|---|
| ex_date | 2026-11-24 |
| distribution_amount | 1.340 |
| currency | USD |
| record_date | 2026-11-24 |
| pay_date | 2026-12-08 |

Vendor verbatim row: `{"ex_date": "2026-11-24", "distribution_amount": "1.340", "distribution_amount_raw": "1.340", "currency": "USD", "record_date": "2026-11-24", "pay_date": "2026-12-08"}`

## 2. Route & Retrieved Documents
13 retrieval attempts, 7 documents retrieved.

| # | Step | Outcome | URL |
|---|---|---|---|
| 1 | nasdaq_alert_lookup | SKIPPED_DEAD_END | https://api.nasdaq.com/api/quote/jnj/dividends?assetclass=stocks |
| 2 | sec_submissions | CACHED | https://data.sec.gov/submissions/CIK0000200406.json |
| 3 | sec_filing_index | CACHED | https://www.sec.gov/Archives/edgar/data/200406/000020040626000197/index.json |
| 4 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/200406/000020040626000197/jnj-20260927.htm |
| 5 | sec_filing_index | CACHED | https://www.sec.gov/Archives/edgar/data/200406/000020040626000189/index.json |
| 6 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/200406/000020040626000189/a2026q3exhibit991.htm |
| 7 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/200406/000020040626000189/a2026q3exhibit992.htm |
| 8 | sec_window_widened | OK | — |
| 9 | sec_filing_index | CACHED | https://www.sec.gov/Archives/edgar/data/200406/000020040626000167/index.json |
| 10 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/200406/000020040626000167/pressrelease08042026.htm |
| 11 | sec_xbrl_concept | CACHED | https://data.sec.gov/api/xbrl/companyconcept/CIK0000200406/us-gaap/CommonStockDividendsPerShareDeclared.json |
| 12 | sec_xbrl_concept | CACHED | https://data.sec.gov/api/xbrl/companyconcept/CIK0000200406/us-gaap/CommonStockDividendsPerShareCashPaid.json |
| 13 | xbrl_probe | NO_FIELD_EVIDENCE | https://data.sec.gov/api/xbrl/companyconcept/CIK0000200406/us-gaap/CommonStockDividendsPerShareDeclared.json |

## 3. Supporting Evidence
| Field | Value | Method | Source | Extractor | Quotation |
|---|---|---|---|---|---|


## 4. Validation Checks
| Layer | Check | Result | Detail |
|---|---|---|---|
| IDENTITY | security_identity | PASS | ticker->CIK via SEC company_tickers.json |
| TEMPORAL | as_of_cutoff | PASS | 0 doc(s) published after as-of; 1 usable |
| TEMPORAL | temporal_availability | PASS | 0 undated doc(s) cannot be shown to exist at as-of |
| IDENTITY | event_identity | FAIL | 0 matched / 1 unmatched; anchored on record/pay dates only, never on the claimed amount |
| FIELD | ex_date_provenance | FAIL | EXPLICIT = quoted by a source; RULE_DERIVED = settlement convention applied to a quoted record date |
| CORROBORATION | source_independence | PASS | case level L0_NONE; L2_ECHO means one document seen twice, not two sources |
| SEMANTIC | date_role_semantics | PASS |  |
| SHAPE | event_shape_supported | PASS | declaration matches the five-field cash contract |
| IDENTITY | security_class | PASS | no declaration names a preferred, depositary or non-A class security |
| FINALITY | event_type_finality | PASS | claim event_type=CASH_DISTRIBUTION |
| FIELD | field_evidence_match | PASS | distribution_amount=MISSING; currency=MISSING; ex_date=MISSING; record_date=MISSING; pay_date=MISSING |
| SCHEMA | schema_required_fields | PASS | US-DIST five-field contract; AF-critical = distribution_amount, currency, ex_date |

Excluded: event identity unmatched: `[{"url": "https://www.sec.gov/Archives/edgar/data/200406/000020040626000197/jnj-20260927.htm", "why": "record_date differs by 91 days"}]`

## 5. Final Output
Status **BLOCKED**, reason codes: EVENT_IDENTITY_UNMATCHED, FIELD_MISSING, NON_CRITICAL_MISSING

| Field | Claimed | Found | Status | AF-critical |
|---|---|---|---|---|
| distribution_amount | 1.340 | None | MISSING | yes |
| currency | USD | None | MISSING | yes |
| ex_date | 2026-11-24 | None | MISSING | yes |
| record_date | 2026-11-24 | None | MISSING | no |
| pay_date | 2026-12-08 | None | MISSING | no |

Downstream impact: the claimed and evidenced amounts agree, or are not comparable; no AF deviation.

Ground truth: expected VERIFIED, label source `pending_review`(not reviewed)
