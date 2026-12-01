# Task 1 walkthrough: AFL-2026-11-18

Route `v1-playbook` · final status **VERIFIED** · split `fresh` · category `normal`

## 1. Original Input & Claim
- Security: AFL / CIK 0000004977 (ticker->CIK via SEC company_tickers.json)
- as-of: 2026-11-28
- Claim source: https://stockanalysis.com/stocks/afl/dividend/ (VENDOR, role CLAIM_ONLY_NEVER_EVIDENCE)
- Claim snapshot sha256: `d8de159e3a8d259173a6b4c884ea21540eb74f1b5ef217468b45ba3e0d7fa219`

| Field | Claimed |
|---|---|
| ex_date | 2026-11-18 |
| distribution_amount | 0.610 |
| currency | USD |
| record_date | 2026-11-18 |
| pay_date | 2026-12-01 |

Vendor verbatim row: `{"ex_date": "2026-11-18", "distribution_amount": "0.610", "distribution_amount_raw": "0.610", "currency": "USD", "record_date": "2026-11-18", "pay_date": "2026-12-01"}`

## 2. Route & Retrieved Documents
7 retrieval attempts, 3 documents retrieved.

| # | Step | Outcome | URL |
|---|---|---|---|
| 1 | nasdaq_alert_lookup | SKIPPED_DEAD_END | https://api.nasdaq.com/api/quote/afl/dividends?assetclass=stocks |
| 2 | sec_submissions | CACHED | https://data.sec.gov/submissions/CIK0000004977.json |
| 3 | sec_filing_index | CACHED | https://www.sec.gov/Archives/edgar/data/4977/000162828026070776/index.json |
| 4 | sec_exhibit_document | CACHED | https://www.sec.gov/Archives/edgar/data/4977/000162828026070776/afl-20260930.htm |
| 5 | issuer_stage | SKIPPED_SUFFICIENT | — |
| 6 | sec_xbrl_concept | CACHED | https://data.sec.gov/api/xbrl/companyconcept/CIK0000004977/us-gaap/CommonStockDividendsPerShareDeclared.json |
| 7 | xbrl_probe | NO_FIELD_EVIDENCE | https://data.sec.gov/api/xbrl/companyconcept/CIK0000004977/us-gaap/CommonStockDividendsPerShareDeclared.json |

## 3. Supporting Evidence
| Field | Value | Method | Source | Extractor | Quotation |
|---|---|---|---|---|---|
| distribution_amount | 0.61 | QUOTATION | REGULATOR | amount_per_share_v1 | (In millions) 2026 2025 Dividends paid in cash $ 898 $ 906 Dividends through issuance of treasury shares 31 33… |
| currency | USD | DERIVATION | REGULATOR | currency_symbol_derived_v1 | (In millions) 2026 2025 Dividends paid in cash $ 898 $ 906 Dividends through issuance of treasury shares 31 33… |
| pay_date | 2026-12-01 | QUOTATION | REGULATOR | pay_payable_v1 | The dividend is payable on December 1, 2026 to shareholders of record at the close of business on November 18,… |
| record_date | 2026-11-18 | QUOTATION | REGULATOR | record_holders_v1 | The dividend is payable on December 1, 2026 to shareholders of record at the close of business on November 18,… |
| ex_date | 2026-11-18 | DERIVATION | REGULATOR | ex_date_from_record_date_v2 | The dividend is payable on December 1, 2026 to shareholders of record at the close of business on November 18,… |

- `distribution_amount` → https://www.sec.gov/Archives/edgar/data/4977/000162828026070776/afl-20260930.htm (span [457120, 457146], published_at 2026-11-05)
- `currency` → https://www.sec.gov/Archives/edgar/data/4977/000162828026070776/afl-20260930.htm (span [457120, 457146], published_at 2026-11-05)
- `pay_date` → https://www.sec.gov/Archives/edgar/data/4977/000162828026070776/afl-20260930.htm (span [457223, 457250], published_at 2026-11-05)
- `record_date` → https://www.sec.gov/Archives/edgar/data/4977/000162828026070776/afl-20260930.htm (span [457254, 457322], published_at 2026-11-05)
- `ex_date` → https://www.sec.gov/Archives/edgar/data/4977/000162828026070776/afl-20260930.htm (span [457254, 457322], published_at 2026-11-05)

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
| distribution_amount | 0.610 | 0.61 | SUPPORTED | yes |
| currency | USD | USD | DERIVED | yes |
| ex_date | 2026-11-18 | 2026-11-18 | DERIVED | yes |
| record_date | 2026-11-18 | 2026-11-18 | SUPPORTED | no |
| pay_date | 2026-12-01 | 2026-12-01 | SUPPORTED | no |

Downstream impact: the claimed and evidenced amounts agree, or are not comparable; no AF deviation.

Ground truth: expected VERIFIED, label source `pending_review`(not reviewed)
