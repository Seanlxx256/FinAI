# Task 1 walkthrough: AVGO-2026-09-21-SYN-SUPPLEMENTAL

Route `v1-playbook` · final status **BLOCKED** · split `holdout` · category `synthetic_supplemental`

## 1. Original Input & Claim
- Security: AVGO / CIK 0001730168 (ticker->CIK via SEC company_tickers.json)
- as-of: 2026-11-28
- Claim source: https://stockanalysis.com/stocks/avgo/dividend/ (VENDOR, role CLAIM_ONLY_NEVER_EVIDENCE)
- Claim snapshot sha256: `cd5d0ba0f2320f185c666b8ef1c1f19a3f522cb7c8e8af88bfa31cedbeb2a688`
- **Constructed perturbation**: `synthetic_second_source:supplemental` applied to AVGO-2026-09-21; the verbatim row below describes the base case, not this variant

| Field | Claimed |
|---|---|
| ex_date | 2026-09-21 |
| distribution_amount | 0.650 |
| currency | USD |
| record_date | 2026-09-21 |
| pay_date | 2026-09-30 |

Vendor verbatim row: `{"ex_date": "2026-09-21", "distribution_amount": "0.650", "distribution_amount_raw": "0.650", "currency": "USD", "record_date": "2026-09-21", "pay_date": "2026-09-30"}`

## 2. Route & Retrieved Documents
9 retrieval attempts, 4 documents retrieved.

| # | Step | Outcome | URL |
|---|---|---|---|
| 1 | nasdaq_alert_lookup | SKIPPED_DEAD_END | https://api.nasdaq.com/api/quote/avgo/dividends?assetclass=stocks |
| 2 | sec_submissions | CACHED | https://data.sec.gov/submissions/CIK0001730168.json |
| 3 | sec_filing_index | CACHED | https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/index.json |
| 4 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm |
| 5 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/ex101severancebenefitagree.htm |
| 6 | issuer_stage | SKIPPED_SUFFICIENT | — |
| 7 | sec_xbrl_concept | CACHED | https://data.sec.gov/api/xbrl/companyconcept/CIK0001730168/us-gaap/CommonStockDividendsPerShareDeclared.json |
| 8 | xbrl_probe | NO_FIELD_EVIDENCE | https://data.sec.gov/api/xbrl/companyconcept/CIK0001730168/us-gaap/CommonStockDividendsPerShareDeclared.json |
| 9 | synthetic_second_source | OK | synthetic://AVGO-2026-09-21-SYN-SUPPLEMENTAL/supplemental |

## 3. Supporting Evidence
| Field | Value | Method | Source | Extractor | Quotation |
|---|---|---|---|---|---|
| distribution_amount | 0.65 | QUOTATION | REGULATOR | amount_per_share_v1 | Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly c… |
| currency | USD | DERIVATION | REGULATOR | currency_symbol_derived_v1 | Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly c… |
| pay_date | 2026-09-30 | QUOTATION | REGULATOR | pay_payable_v1 | Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly c… |
| record_date | 2026-09-21 | QUOTATION | REGULATOR | record_holders_v1 | Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly c… |
| distribution_amount | 0.65 | QUOTATION | REGULATOR | amount_per_share_multi_component_v1 | Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly c… |
| distribution_amount | 0.95 | QUOTATION | REGULATOR | amount_per_share_multi_component_v1 | By: /s/ Amie Thuener Amie Thuener Chief Financial Officer Date: September 9, 2026 52 In addition, the board de… |
| pay_date | 2026-09-30 | QUOTATION | REGULATOR | pay_payable_v1 | Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly c… |
| record_date | 2026-09-21 | QUOTATION | REGULATOR | record_holders_v1 | Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly c… |
| ex_date | 2026-09-21 | DERIVATION | REGULATOR | ex_date_from_record_date_v2 | Subsequent Events Cash Dividends Declared On September 1, 2026 , our Board of Directors declared a quarterly c… |

- `distribution_amount` → https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm (span [72453, 72481], published_at 2026-09-10)
- `currency` → https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm (span [72453, 72481], published_at 2026-09-10)
- `pay_date` → https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm (span [72503, 72532], published_at 2026-09-10)
- `record_date` → https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm (span [72536, 72580], published_at 2026-09-10)
- `distribution_amount` → synthetic://AVGO-2026-09-21-SYN-SUPPLEMENTAL/supplemental (span [72453, 72481], published_at 2026-09-10)
- `distribution_amount` → synthetic://AVGO-2026-09-21-SYN-SUPPLEMENTAL/supplemental (span [213309, 213336], published_at 2026-09-10)
- `pay_date` → synthetic://AVGO-2026-09-21-SYN-SUPPLEMENTAL/supplemental (span [72503, 72532], published_at 2026-09-10)
- `record_date` → synthetic://AVGO-2026-09-21-SYN-SUPPLEMENTAL/supplemental (span [72536, 72580], published_at 2026-09-10)
- `ex_date` → https://www.sec.gov/Archives/edgar/data/1730168/000173016826000080/avgo-20260802.htm (span [72536, 72580], published_at 2026-09-10)

## 4. Validation Checks
| Layer | Check | Result | Detail |
|---|---|---|---|
| IDENTITY | security_identity | PASS | ticker->CIK via SEC company_tickers.json |
| TEMPORAL | as_of_cutoff | PASS | 0 doc(s) published after as-of; 2 usable |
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
Status **BLOCKED**, reason codes: SCOPE_DIFFERENCE_UNRESOLVED, CONFLICTING_EVIDENCE

| Field | Claimed | Found | Status | AF-critical |
|---|---|---|---|---|
| distribution_amount | 0.650 | 0.65 | CONFLICT | yes |
| currency | USD | USD | DERIVED | yes |
| ex_date | 2026-09-21 | 2026-09-21 | DERIVED | yes |
| record_date | 2026-09-21 | 2026-09-21 | SUPPORTED | no |
| pay_date | 2026-09-30 | 2026-09-30 | SUPPORTED | no |

Downstream impact: the claimed and evidenced amounts agree, or are not comparable; no AF deviation.

Ground truth: expected BLOCKED, label source `constructed`(labelled)
