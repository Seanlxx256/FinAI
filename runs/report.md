# US-DIST Routing Improvement — Paired Evaluation

Generated: 2026-11-30T07:04:11+00:00

## Protocol

- **mode**: replay (identical snapshots for both routes)
- **warm**: live, both routes, all cases, learn=False
- **train**: replay, candidate, dev split only, learn=True
- **measure**: replay, both routes, all cases, learn=False
- **cases**: 91
- **dev_cases**: 43
- **holdout_cases**: 30

## Results

### All cases

| Metric | Denominator | v0-naive | v1-playbook |
|---|---|---|---|
| Cases (correctness sample) | — | 68 | 68 |
| Distinct base events (n) | count | 24 | 24 |
| Max cases derived from one event | — | 19 | 19 |
| Constructed share of sample % | — | 66.18 | 66.18 |
| REAL payer cases (n) | count | 23 | 23 |
| REAL Complete-field Coverage % | REAL payer cases (23) | 30.43 | 60.87 |
| REAL VERIFIED % | REAL payer cases (23) | 21.74 | 52.17 |
| All-sample Coverage % (inflated by variants) | scored cases (68) | 10.29 | 70.59 |
| Scored cases (n) | count | 68 | 68 |
| Labelled cases (n) | count | 45 | 45 |
| Constructed cases (n) | count | 45 | 45 |
| Machine-attested cases (n) | count | 7 | 7 |
| Evidence-reviewed Correctness % | evidence-reviewed (52) | 80.77 | 98.08 |
| Evidence-reviewed cases (n) | count | 52 | 52 |
| Retrieval Attempts (mean) | scored cases (68) | 15.09 | 12.68 |
| Retrieval Attempts (total) | scored cases (68) | 1026 | 862 |
| Modeled live latency median (ms) | scored cases (68) | 12600.0 | 9000.0 |
| Modeled live latency P95 (ms) | scored cases (68) | 13500.0 | 15677.0 |
| Replay CPU median (ms, candidate does more parsing) | scored cases (68) | 128.0 | 186.5 |
| VERIFIED time-anchorable at ex-date % | VERIFIED outputs (14) | 20.0 | 75.0 |
| VERIFIED relying on later filings (n) | count | 1 | 1 |
| VERIFIED on undated web evidence (n) | count | 3 | 2 |
| Operational scenario cases (n) | count | 23 | 23 |
| Operational VERIFIED % (as-of = ex-date) | operational cases (23) | 4.35 | 39.13 |
| Operational: undated evidence excluded (n) | count | 11 | 6 |
| Operational: filing not yet public (n) | count | 3 | 2 |
| Constructed-case Correctness % | constructed cases (45) | 88.89 | 97.78 |
| Human-reviewed cases (n) | count | 0 | 0 |
| Manually Reviewed Correctness % | human-reviewed (0) | None | None |
| Machine-attested Correctness % | machine-attested (7) | 28.57 | 100.0 |
| Over-abstention % (REAL, upper bound) | REAL payer cases (23) | 78.26 | 47.83 |
| REAL payer cases still blocked (n) | count | 18 | 11 |
| Over-abstention % (reviewed-only, circular) | evidence-reviewed (52) | 77.78 | 0.0 |
| Unreviewed real cases still blocked (n) | count | 13 | 11 |
| Appropriate Abstention % | abstention cases (43) | 100.0 | 100.0 |
| Abstention cases (n) | count | 43 | 43 |
| False Verification % | VERIFIED outputs (14) | 0.0 | 0.0 |
| False Verification one-sided 95% upper bound % | VERIFIED outputs (14) | 45.07 | 19.26 |
| False Verification 95% upper bound % (REAL events only) | — | 45.07 | 22.09 |
| Evidence Citation Accuracy % | quoted fields | 100.0 | 100.0 |
| Constructed conflict cases (n) | count | 20 | 20 |
| Conflict Status Accuracy % | conflict cases (20) | 90.0 | 100.0 |
| Conflict Diagnosis Precision % | conflict cases (20) | 0.0 | 100.0 |
| VERIFIED outputs (n) | count | 5 | 14 |
| Single-source VERIFIED % | VERIFIED outputs (14) | 80.0 | 100.0 |
| Echo Rate % (same release counted twice) | evidence items | 0.0 | 0.0 |
| Corroboration Rate % (L3+ on AF-critical) | VERIFIED outputs (14) | 20.0 | 0.0 |
| Amount Corroboration Rate % (L3+, same period) | VERIFIED outputs (14) | 20.0 | 14.29 |
| Amount rate-agreement only % (L2_RATE) | VERIFIED outputs (14) | 0.0 | 14.29 |
| Fallback ladder invoked % | documents fetched | 0.0 | 100.0 |
| Structured-fact evidence % | documents fetched | 0.0 | 17.65 |
| Embedded-JSON recovery % | documents fetched | 0.0 | 0.0 |
| Field-level Echo % | evidence items | None | None |
| DRIFT: unknown event class % | documents fetched | 2.94 | 5.88 |
| DRIFT: extraction gap % (nothing parsed) | documents fetched | 0.0 | 0.0 |
| DRIFT: wrong-period document % (parsed, rejected) | documents fetched | 8.82 | 13.24 |
| DRIFT: unrecognised shape % | documents fetched | 0.0 | 11.76 |
| DRIFT: novel evidence domain % | documents fetched | 8.82 | 23.53 |

### Development split

| Metric | Denominator | v0-naive | v1-playbook |
|---|---|---|---|
| Cases (correctness sample) | — | 35 | 35 |
| Distinct base events (n) | count | 9 | 9 |
| Max cases derived from one event | — | 19 | 19 |
| Constructed share of sample % | — | 77.14 | 77.14 |
| REAL payer cases (n) | count | 8 | 8 |
| REAL Complete-field Coverage % | REAL payer cases (8) | 0.0 | 37.5 |
| REAL VERIFIED % | REAL payer cases (8) | 0.0 | 37.5 |
| All-sample Coverage % (inflated by variants) | scored cases (35) | 0.0 | 77.14 |
| Scored cases (n) | count | 35 | 35 |
| Labelled cases (n) | count | 27 | 27 |
| Constructed cases (n) | count | 27 | 27 |
| Machine-attested cases (n) | count | 3 | 3 |
| Evidence-reviewed Correctness % | evidence-reviewed (30) | 80.0 | 100.0 |
| Evidence-reviewed cases (n) | count | 30 | 30 |
| Retrieval Attempts (mean) | scored cases (35) | 15.89 | 13.03 |
| Retrieval Attempts (total) | scored cases (35) | 556 | 456 |
| Modeled live latency median (ms) | scored cases (35) | 12600.0 | 9000.0 |
| Modeled live latency P95 (ms) | scored cases (35) | 13500.0 | 15300.0 |
| Replay CPU median (ms, candidate does more parsing) | scored cases (35) | 127 | 203 |
| VERIFIED time-anchorable at ex-date % | VERIFIED outputs (4) | None | 100.0 |
| VERIFIED relying on later filings (n) | count | 0 | 0 |
| VERIFIED on undated web evidence (n) | count | 0 | 0 |
| Operational scenario cases (n) | count | 8 | 8 |
| Operational VERIFIED % (as-of = ex-date) | operational cases (8) | 0.0 | 37.5 |
| Operational: undated evidence excluded (n) | count | 3 | 2 |
| Operational: filing not yet public (n) | count | 1 | 1 |
| Constructed-case Correctness % | constructed cases (27) | 88.89 | 100.0 |
| Human-reviewed cases (n) | count | 0 | 0 |
| Manually Reviewed Correctness % | human-reviewed (0) | None | None |
| Machine-attested Correctness % | machine-attested (3) | 0.0 | 100.0 |
| Over-abstention % (REAL, upper bound) | REAL payer cases (8) | 100.0 | 62.5 |
| REAL payer cases still blocked (n) | count | 8 | 5 |
| Over-abstention % (reviewed-only, circular) | evidence-reviewed (30) | 100.0 | 0.0 |
| Unreviewed real cases still blocked (n) | count | 5 | 5 |
| Appropriate Abstention % | abstention cases (26) | 100.0 | 100.0 |
| Abstention cases (n) | count | 26 | 26 |
| False Verification % | VERIFIED outputs (4) | None | 0.0 |
| False Verification one-sided 95% upper bound % | VERIFIED outputs (4) | None | 52.71 |
| False Verification 95% upper bound % (REAL events only) | — | None | 63.16 |
| Evidence Citation Accuracy % | quoted fields | None | 100.0 |
| Constructed conflict cases (n) | count | 10 | 10 |
| Conflict Status Accuracy % | conflict cases (10) | 90.0 | 100.0 |
| Conflict Diagnosis Precision % | conflict cases (10) | 0.0 | 100.0 |
| VERIFIED outputs (n) | count | 0 | 4 |
| Single-source VERIFIED % | VERIFIED outputs (4) | None | 100.0 |
| Echo Rate % (same release counted twice) | evidence items | None | 0.0 |
| Corroboration Rate % (L3+ on AF-critical) | VERIFIED outputs (4) | None | 0.0 |
| Amount Corroboration Rate % (L3+, same period) | VERIFIED outputs (4) | None | 0.0 |
| Amount rate-agreement only % (L2_RATE) | VERIFIED outputs (4) | None | 50.0 |
| Fallback ladder invoked % | documents fetched | 0.0 | 100.0 |
| Structured-fact evidence % | documents fetched | 0.0 | 0.0 |
| Embedded-JSON recovery % | documents fetched | 0.0 | 0.0 |
| Field-level Echo % | evidence items | None | None |
| DRIFT: unknown event class % | documents fetched | 0.0 | 2.86 |
| DRIFT: extraction gap % (nothing parsed) | documents fetched | 0.0 | 0.0 |
| DRIFT: wrong-period document % (parsed, rejected) | documents fetched | 11.43 | 11.43 |
| DRIFT: unrecognised shape % | documents fetched | 0.0 | 11.43 |
| DRIFT: novel evidence domain % | documents fetched | 0.0 | 0.0 |

### Held-out issuers (CONTAMINATED: rules were tuned on these)

| Metric | Denominator | v0-naive | v1-playbook |
|---|---|---|---|
| Cases (correctness sample) | — | 24 | 24 |
| Distinct base events (n) | count | 6 | 6 |
| Max cases derived from one event | — | 11 | 11 |
| Constructed share of sample % | — | 75.0 | 75.0 |
| REAL payer cases (n) | count | 6 | 6 |
| REAL Complete-field Coverage % | REAL payer cases (6) | 33.33 | 83.33 |
| REAL VERIFIED % | REAL payer cases (6) | 33.33 | 83.33 |
| All-sample Coverage % (inflated by variants) | scored cases (24) | 8.33 | 62.5 |
| Scored cases (n) | count | 24 | 24 |
| Labelled cases (n) | count | 18 | 18 |
| Constructed cases (n) | count | 18 | 18 |
| Machine-attested cases (n) | count | 4 | 4 |
| Evidence-reviewed Correctness % | evidence-reviewed (22) | 81.82 | 95.45 |
| Evidence-reviewed cases (n) | count | 22 | 22 |
| Retrieval Attempts (mean) | scored cases (24) | 14.12 | 10.96 |
| Retrieval Attempts (total) | scored cases (24) | 339 | 263 |
| Modeled live latency median (ms) | scored cases (24) | 12150.0 | 5400.0 |
| Modeled live latency P95 (ms) | scored cases (24) | 12600.0 | 13500.0 |
| Replay CPU median (ms, candidate does more parsing) | scored cases (24) | 184.0 | 126.5 |
| VERIFIED time-anchorable at ex-date % | VERIFIED outputs (6) | 50.0 | 80.0 |
| VERIFIED relying on later filings (n) | count | 0 | 0 |
| VERIFIED on undated web evidence (n) | count | 1 | 1 |
| Operational scenario cases (n) | count | 6 | 6 |
| Operational VERIFIED % (as-of = ex-date) | operational cases (6) | 16.67 | 66.67 |
| Operational: undated evidence excluded (n) | count | 2 | 1 |
| Operational: filing not yet public (n) | count | 1 | 0 |
| Constructed-case Correctness % | constructed cases (18) | 88.89 | 94.44 |
| Human-reviewed cases (n) | count | 0 | 0 |
| Manually Reviewed Correctness % | human-reviewed (0) | None | None |
| Machine-attested Correctness % | machine-attested (4) | 50.0 | 100.0 |
| Over-abstention % (REAL, upper bound) | REAL payer cases (6) | 66.67 | 16.67 |
| REAL payer cases still blocked (n) | count | 4 | 1 |
| Over-abstention % (reviewed-only, circular) | evidence-reviewed (22) | 60.0 | 0.0 |
| Unreviewed real cases still blocked (n) | count | 2 | 1 |
| Appropriate Abstention % | abstention cases (17) | 100.0 | 100.0 |
| Abstention cases (n) | count | 17 | 17 |
| False Verification % | VERIFIED outputs (6) | 0.0 | 0.0 |
| False Verification one-sided 95% upper bound % | VERIFIED outputs (6) | 77.64 | 39.3 |
| False Verification 95% upper bound % (REAL events only) | — | 77.64 | 45.07 |
| Evidence Citation Accuracy % | quoted fields | 100.0 | 100.0 |
| Constructed conflict cases (n) | count | 10 | 10 |
| Conflict Status Accuracy % | conflict cases (10) | 90.0 | 100.0 |
| Conflict Diagnosis Precision % | conflict cases (10) | 0.0 | 100.0 |
| VERIFIED outputs (n) | count | 2 | 6 |
| Single-source VERIFIED % | VERIFIED outputs (6) | 100.0 | 100.0 |
| Echo Rate % (same release counted twice) | evidence items | 0.0 | 0.0 |
| Corroboration Rate % (L3+ on AF-critical) | VERIFIED outputs (6) | 0.0 | 0.0 |
| Amount Corroboration Rate % (L3+, same period) | VERIFIED outputs (6) | 0.0 | 16.67 |
| Amount rate-agreement only % (L2_RATE) | VERIFIED outputs (6) | 0.0 | 0.0 |
| Fallback ladder invoked % | documents fetched | 0.0 | 100.0 |
| Structured-fact evidence % | documents fetched | 0.0 | 37.5 |
| Embedded-JSON recovery % | documents fetched | 0.0 | 0.0 |
| Field-level Echo % | evidence items | None | None |
| DRIFT: unknown event class % | documents fetched | 0.0 | 4.17 |
| DRIFT: extraction gap % (nothing parsed) | documents fetched | 0.0 | 0.0 |
| DRIFT: wrong-period document % (parsed, rejected) | documents fetched | 4.17 | 4.17 |
| DRIFT: unrecognised shape % | documents fetched | 0.0 | 16.67 |
| DRIFT: novel evidence domain % | documents fetched | 4.17 | 41.67 |

### FRESH issuers (fetched as a clean split; rules changed since — no longer one-shot)

| Metric | Denominator | v0-naive | v1-playbook |
|---|---|---|---|
| Cases (correctness sample) | — | 9 | 9 |
| Distinct base events (n) | count | 9 | 9 |
| Max cases derived from one event | — | 1 | 1 |
| Constructed share of sample % | — | 0.0 | 0.0 |
| REAL payer cases (n) | count | 9 | 9 |
| REAL Complete-field Coverage % | REAL payer cases (9) | 55.56 | 66.67 |
| REAL VERIFIED % | REAL payer cases (9) | 33.33 | 44.44 |
| All-sample Coverage % (inflated by variants) | scored cases (9) | 55.56 | 66.67 |
| Scored cases (n) | count | 9 | 9 |
| Labelled cases (n) | count | 0 | 0 |
| Constructed cases (n) | count | 0 | 0 |
| Machine-attested cases (n) | count | 0 | 0 |
| Evidence-reviewed Correctness % | evidence-reviewed (0) | None | None |
| Evidence-reviewed cases (n) | count | 0 | 0 |
| Retrieval Attempts (mean) | scored cases (9) | 14.56 | 15.89 |
| Retrieval Attempts (total) | scored cases (9) | 131 | 143 |
| Modeled live latency median (ms) | scored cases (9) | 11700.0 | 14400.0 |
| Modeled live latency P95 (ms) | scored cases (9) | 12600.0 | 16200.0 |
| Replay CPU median (ms, candidate does more parsing) | scored cases (9) | 69 | 213 |
| VERIFIED time-anchorable at ex-date % | VERIFIED outputs (4) | 0.0 | 50.0 |
| VERIFIED relying on later filings (n) | count | 1 | 1 |
| VERIFIED on undated web evidence (n) | count | 2 | 1 |
| Operational scenario cases (n) | count | 9 | 9 |
| Operational VERIFIED % (as-of = ex-date) | operational cases (9) | 0.0 | 22.22 |
| Operational: undated evidence excluded (n) | count | 6 | 3 |
| Operational: filing not yet public (n) | count | 1 | 1 |
| Constructed-case Correctness % | constructed cases (0) | None | None |
| Human-reviewed cases (n) | count | 0 | 0 |
| Manually Reviewed Correctness % | human-reviewed (0) | None | None |
| Machine-attested Correctness % | machine-attested (0) | None | None |
| Over-abstention % (REAL, upper bound) | REAL payer cases (9) | 66.67 | 55.56 |
| REAL payer cases still blocked (n) | count | 6 | 5 |
| Over-abstention % (reviewed-only, circular) | evidence-reviewed (0) | None | None |
| Unreviewed real cases still blocked (n) | count | 6 | 5 |
| Appropriate Abstention % | abstention cases (0) | None | None |
| Abstention cases (n) | count | 0 | 0 |
| False Verification % | VERIFIED outputs (4) | 0.0 | 0.0 |
| False Verification one-sided 95% upper bound % | VERIFIED outputs (4) | 63.16 | 52.71 |
| False Verification 95% upper bound % (REAL events only) | — | 63.16 | 52.71 |
| Evidence Citation Accuracy % | quoted fields | 100.0 | 100.0 |
| Constructed conflict cases (n) | count | 0 | 0 |
| Conflict Status Accuracy % | conflict cases (0) | None | None |
| Conflict Diagnosis Precision % | conflict cases (0) | None | None |
| VERIFIED outputs (n) | count | 3 | 4 |
| Single-source VERIFIED % | VERIFIED outputs (4) | 66.67 | 100.0 |
| Echo Rate % (same release counted twice) | evidence items | 0.0 | 0.0 |
| Corroboration Rate % (L3+ on AF-critical) | VERIFIED outputs (4) | 33.33 | 0.0 |
| Amount Corroboration Rate % (L3+, same period) | VERIFIED outputs (4) | 33.33 | 25.0 |
| Amount rate-agreement only % (L2_RATE) | VERIFIED outputs (4) | 0.0 | 0.0 |
| Fallback ladder invoked % | documents fetched | 0.0 | 100.0 |
| Structured-fact evidence % | documents fetched | 0.0 | 33.33 |
| Embedded-JSON recovery % | documents fetched | 0.0 | 0.0 |
| Field-level Echo % | evidence items | None | None |
| DRIFT: unknown event class % | documents fetched | 22.22 | 22.22 |
| DRIFT: extraction gap % (nothing parsed) | documents fetched | 0.0 | 0.0 |
| DRIFT: wrong-period document % (parsed, rejected) | documents fetched | 11.11 | 44.44 |
| DRIFT: unrecognised shape % | documents fetched | 0.0 | 0.0 |
| DRIFT: novel evidence domain % | documents fetched | 55.56 | 66.67 |

## Ablation — which change actually pays

Each row disables ONE candidate mechanism and re-measures on the
identical snapshots. `delta` is the drop versus the full candidate.

| Disabled | REAL VERIFIED % | REAL coverage % | Attempts mean | Δ VERIFIED pp |
|---|---|---|---|---|
| playbook | 52.17 | 60.87 | 12.87 | 0.0 |
| date_aware | 47.83 | 52.17 | 12.69 | -4.34 |
| event_aware | 47.83 | 56.52 | 12.47 | -4.34 |
| xbrl | 52.17 | 60.87 | 10.62 | 0.0 |
| exhibits | 21.74 | 34.78 | 9.4 | -30.43 |
| periodic_footnote | 52.17 | 60.87 | 11.75 | 0.0 |
| embedded | 52.17 | 60.87 | 12.69 | 0.0 |
| window_retry | 52.17 | 60.87 | 11.65 | 0.0 |

| (none — full candidate) | 52.17 | 60.87 | 12.69 | 0 |


## Where the candidate is WORSE

Generated by comparing every directional metric, not by picking a
few. An average improvement can hide a tail regression: the candidate
reads more documents per case, so it can search longer on an issuer
it has no playbook for even while the overall mean falls.

Latency here is MODELLED from observed per-URL live cost, not a
measured network SLA. It is a policy-cost comparison, not a promise.

| Split | Metric | v0-naive | v1-playbook | Change (adverse) |
|---|---|---|---|---|
| all | Modelled live latency (P95 ms) | 13500.0 | 15677.0 | 2177.0 |
| all | Replay CPU (median ms) | 128.0 | 186.5 | 58.5 |
| all | Replay CPU (P95 ms) | 207 | 396 | 189 |
| dev | Modelled live latency (P95 ms) | 13500.0 | 15300.0 | 1800.0 |
| dev | Replay CPU (median ms) | 127 | 203 | 76 |
| dev | Replay CPU (P95 ms) | 144 | 411 | 267 |
| holdout | Modelled live latency (P95 ms) | 12600.0 | 13500.0 | 900.0 |
| holdout | Replay CPU (P95 ms) | 210 | 230 | 20 |
| fresh | Retrieval attempts (mean) | 14.56 | 15.89 | 1.33 |
| fresh | Retrieval attempts (total) | 131 | 143 | 12 |
| fresh | Modelled live latency (mean ms) | 12200.0 | 12517.9 | 317.9 |
| fresh | Modelled live latency (median ms) | 11700.0 | 14400.0 | 2700.0 |
| fresh | Modelled live latency (P95 ms) | 12600.0 | 16200.0 | 3600.0 |
| fresh | Replay CPU (median ms) | 69 | 213 | 144 |
| fresh | Replay CPU (P95 ms) | 154 | 341 | 187 |

## Per-case detail

| Case | Split | Category | Expected | v0 | v1 | Attempts v0→v1 | Modeled ms v0→v1 |
|---|---|---|---|---|---|---|---|
| AAPL-2026-11-12 | dev | normal | VERIFIED | Status.BLOCKED | Status.VERIFIED | 17→15 | 13500.0→9000.0 |
| AAPL-2026-11-12-AMT10 | dev | amount_error | BLOCKED | Status.BLOCKED | Status.BLOCKED | 16→15 | 12600.0→9000.0 |
| AAPL-2026-11-12-ASOF | dev | future_asof | BLOCKED | Status.BLOCKED | Status.BLOCKED | 16→15 | 12600.0→9000.0 |
| AAPL-2026-11-12-CCY | dev | currency_error | BLOCKED | Status.BLOCKED | Status.BLOCKED | 16→15 | 12600.0→9000.0 |
| AAPL-2026-11-12-EXDATE21 | dev | date_error | BLOCKED | Status.BLOCKED | Status.BLOCKED | 16→9 | 12600.0→6300.0 |
| AAPL-2026-11-12-EXDATE40 | dev | date_error | BLOCKED | Status.BLOCKED | Status.BLOCKED | 16→16 | 12600.0→9900.0 |
| AAPL-2026-11-12-EXDATE7 | dev | date_error | BLOCKED | Status.BLOCKED | Status.BLOCKED | 16→15 | 12600.0→9000.0 |
| AAPL-2026-11-12-NOPAY | dev | missing_field | INDICATIVE | Status.BLOCKED | Status.INDICATIVE | 16→15 | 12600.0→9000.0 |
| AAPL-2026-11-12-OPS | dev | operational | VERIFIED | Status.BLOCKED | Status.VERIFIED | 16→15 | 12600.0→9000.0 |
| AAPL-2026-11-12-PAYDATE | dev | date_error | BLOCKED | Status.BLOCKED | Status.BLOCKED | 16→15 | 12600.0→9000.0 |
| AAPL-2026-11-12-SHAPE-DRIP | dev | shape_drip | BLOCKED | Status.BLOCKED | Status.BLOCKED | 16→16 | 12600.0→9000.0 |
| AAPL-2026-11-12-SHAPE-INSTALMENT | dev | shape_instalment | BLOCKED | Status.BLOCKED | Status.BLOCKED | 16→16 | 12600.0→9000.0 |
| AAPL-2026-11-12-SHAPE-PENDING | dev | shape_pending | BLOCKED | Status.BLOCKED | Status.BLOCKED | 16→16 | 12600.0→9000.0 |
| AAPL-2026-11-12-SHAPE-SCRIP | dev | shape_scrip | BLOCKED | Status.BLOCKED | Status.BLOCKED | 16→16 | 12600.0→9000.0 |
| AAPL-2026-11-12-SYN-AGGREGATE_TOTAL | dev | synthetic_aggregate_total | BLOCKED | Status.BLOCKED | Status.BLOCKED | 16→16 | 12600.0→9000.0 |
| AAPL-2026-11-12-SYN-AMOUNT_X10 | dev | synthetic_amount_x10 | BLOCKED | Status.BLOCKED | Status.BLOCKED | 16→16 | 12600.0→9000.0 |
| AAPL-2026-11-12-SYN-CURRENCY_CAD | dev | synthetic_currency_cad | BLOCKED | Status.BLOCKED | Status.BLOCKED | 16→16 | 12600.0→9000.0 |
| AAPL-2026-11-12-SYN-FUTURE_PUBLISH | dev | synthetic_future_publish | VERIFIED | Status.BLOCKED | Status.VERIFIED | 16→16 | 12600.0→9000.0 |
| AAPL-2026-11-12-SYN-PAY_PLUS7 | dev | synthetic_pay_plus7 | BLOCKED | Status.BLOCKED | Status.BLOCKED | 16→16 | 12600.0→9000.0 |
| AAPL-2026-11-12-SYN-SUPPLEMENTAL | dev | synthetic_supplemental | BLOCKED | Status.BLOCKED | Status.BLOCKED | 16→16 | 12600.0→9000.0 |
| ADP-2026-09-11 | fresh | normal | VERIFIED | Status.BLOCKED | Status.BLOCKED | 15→15 | 12600.0→11700.0 |
| ADP-2026-09-11-OPS | fresh | operational | VERIFIED | Status.BLOCKED | Status.BLOCKED | 15→15 | 12600.0→11700.0 |
| AFL-2026-11-18 | fresh | normal | VERIFIED | Status.BLOCKED | Status.VERIFIED | 15→5 | 12600.0→2700.0 |
| AFL-2026-11-18-OPS | fresh | operational | VERIFIED | Status.BLOCKED | Status.VERIFIED | 15→5 | 12600.0→2700.0 |
| AMZN-2026-11-28-NOPAYOUT | dev | non_payer | BLOCKED | Status.BLOCKED | Status.BLOCKED | 15→17 | 12600.0→15677.0 |
| AVGO-2026-09-21 | holdout | normal | VERIFIED | Status.BLOCKED | Status.VERIFIED | 13→6 | 9900.0→3600.0 |
| AVGO-2026-09-21-OPS | holdout | operational | VERIFIED | Status.BLOCKED | Status.VERIFIED | 13→6 | 9900.0→3600.0 |
| AVGO-2026-09-21-SHAPE-DRIP | holdout | shape_drip | BLOCKED | Status.BLOCKED | Status.BLOCKED | 13→7 | 9900.0→3600.0 |
| AVGO-2026-09-21-SHAPE-INSTALMENT | holdout | shape_instalment | BLOCKED | Status.BLOCKED | Status.BLOCKED | 13→7 | 9900.0→3600.0 |
| AVGO-2026-09-21-SHAPE-PENDING | holdout | shape_pending | BLOCKED | Status.BLOCKED | Status.BLOCKED | 13→7 | 9900.0→3600.0 |
| AVGO-2026-09-21-SHAPE-SCRIP | holdout | shape_scrip | BLOCKED | Status.BLOCKED | Status.BLOCKED | 13→7 | 9900.0→3600.0 |
| AVGO-2026-09-21-SYN-AGGREGATE_TOTAL | holdout | synthetic_aggregate_total | BLOCKED | Status.BLOCKED | Status.BLOCKED | 13→7 | 9900.0→3600.0 |
| AVGO-2026-09-21-SYN-AMOUNT_X10 | holdout | synthetic_amount_x10 | BLOCKED | Status.BLOCKED | Status.BLOCKED | 13→7 | 9900.0→3600.0 |
| AVGO-2026-09-21-SYN-CURRENCY_CAD | holdout | synthetic_currency_cad | BLOCKED | Status.BLOCKED | Status.BLOCKED | 13→7 | 9900.0→3600.0 |
| AVGO-2026-09-21-SYN-FUTURE_PUBLISH | holdout | synthetic_future_publish | VERIFIED | Status.BLOCKED | Status.VERIFIED | 13→7 | 9900.0→3600.0 |
| AVGO-2026-09-21-SYN-PAY_PLUS7 | holdout | synthetic_pay_plus7 | BLOCKED | Status.BLOCKED | Status.BLOCKED | 13→7 | 9900.0→3600.0 |
| AVGO-2026-09-21-SYN-SUPPLEMENTAL | holdout | synthetic_supplemental | BLOCKED | Status.BLOCKED | Status.BLOCKED | 13→7 | 9900.0→3600.0 |
| CSCO-2026-10-02 | holdout | normal | VERIFIED | Status.BLOCKED | Status.VERIFIED | 16→8 | 13500.0→5400.0 |
| CSCO-2026-10-02-OPS | holdout | operational | VERIFIED | Status.BLOCKED | Status.VERIFIED | 16→8 | 13500.0→5400.0 |
| DUK-2026-11-13 | fresh | normal | VERIFIED | Status.BLOCKED | Status.BLOCKED | 14→20 | 11700.0→16200.0 |
| DUK-2026-11-13-OPS | fresh | operational | VERIFIED | Status.BLOCKED | Status.BLOCKED | 14→20 | 11700.0→16200.0 |
| EMR-2026-11-13 | fresh | normal | VERIFIED | Status.VERIFIED | Status.VERIFIED | 15→19 | 12600.0→15300.0 |
| EMR-2026-11-13-OPS | fresh | operational | VERIFIED | Status.BLOCKED | Status.VERIFIED | 15→19 | 12600.0→15300.0 |
| HD-2026-09-03 | holdout | normal | VERIFIED | Status.BLOCKED | Status.VERIFIED | 14→18 | 11700.0→14400.0 |
| HD-2026-09-03-OPS | holdout | operational | VERIFIED | Status.BLOCKED | Status.BLOCKED | 14→18 | 11700.0→14400.0 |
| HSY-2026-11-16 | fresh | normal | VERIFIED | Status.BLOCKED | Status.BLOCKED | 16→19 | 13500.0→16361.0 |
| HSY-2026-11-16-OPS | fresh | operational | VERIFIED | Status.BLOCKED | Status.BLOCKED | 16→19 | 13500.0→16361.0 |
| IBM-2026-11-10 | holdout | normal | VERIFIED | Status.VERIFIED | Status.VERIFIED | 16→8 | 13500.0→5400.0 |
| IBM-2026-11-10-OPS | holdout | operational | VERIFIED | Status.VERIFIED | Status.VERIFIED | 16→8 | 13500.0→5400.0 |
| ITW-2026-09-30 | fresh | normal | VERIFIED | Status.BLOCKED | Status.BLOCKED | 14→16 | 11700.0→12600.0 |
| ITW-2026-09-30-OPS | fresh | operational | VERIFIED | Status.BLOCKED | Status.BLOCKED | 14→16 | 11700.0→12600.0 |
| JNJ-2026-11-24 | dev | normal | VERIFIED | Status.BLOCKED | Status.BLOCKED | 16→12 | 13500.0→9000.0 |
| JNJ-2026-11-24-OPS | dev | operational | VERIFIED | Status.BLOCKED | Status.BLOCKED | 16→12 | 13500.0→9000.0 |
| KO-2026-09-15 | dev | normal | VERIFIED | Status.BLOCKED | Status.VERIFIED | 16→6 | 13500.0→3600.0 |
| KO-2026-09-15-AMT10 | dev | amount_error | BLOCKED | Status.BLOCKED | Status.BLOCKED | 16→6 | 13500.0→3600.0 |
| KO-2026-09-15-ASOF | dev | future_asof | BLOCKED | Status.BLOCKED | Status.BLOCKED | 16→6 | 13500.0→3600.0 |
| KO-2026-09-15-CCY | dev | currency_error | BLOCKED | Status.BLOCKED | Status.BLOCKED | 16→6 | 13500.0→3600.0 |
| KO-2026-09-15-EXDATE21 | dev | date_error | BLOCKED | Status.BLOCKED | Status.BLOCKED | 16→6 | 13500.0→3600.0 |
| KO-2026-09-15-EXDATE40 | dev | date_error | BLOCKED | Status.BLOCKED | Status.BLOCKED | 16→6 | 13500.0→3600.0 |
| KO-2026-09-15-EXDATE7 | dev | date_error | BLOCKED | Status.BLOCKED | Status.BLOCKED | 16→6 | 13500.0→3600.0 |
| KO-2026-09-15-NOPAY | dev | missing_field | INDICATIVE | Status.BLOCKED | Status.INDICATIVE | 16→6 | 13500.0→3600.0 |
| KO-2026-09-15-OPS | dev | operational | VERIFIED | Status.BLOCKED | Status.VERIFIED | 16→6 | 13500.0→3600.0 |
| KO-2026-09-15-PAYDATE | dev | date_error | BLOCKED | Status.BLOCKED | Status.BLOCKED | 16→6 | 13500.0→3600.0 |
| MAIN-2026-11-06 | dev | normal | VERIFIED | Status.BLOCKED | Status.BLOCKED | 14→21 | 11700.0→18252.0 |
| MAIN-2026-11-06-OPS | dev | operational | VERIFIED | Status.BLOCKED | Status.BLOCKED | 14→21 | 11700.0→18252.0 |
| MSFT-2026-11-19 | dev | normal | VERIFIED | Status.BLOCKED | Status.VERIFIED | 16→14 | 13500.0→10800.0 |
| MSFT-2026-11-19-OPS | dev | operational | VERIFIED | Status.BLOCKED | Status.VERIFIED | 16→14 | 13500.0→10800.0 |
| NUE-2026-09-30 | fresh | normal | VERIFIED | Status.VERIFIED | Status.VERIFIED | 14→11 | 11700.0→7200.0 |
| NUE-2026-09-30-OPS | fresh | operational | VERIFIED | Status.BLOCKED | Status.BLOCKED | 14→11 | 11700.0→7200.0 |
| O-2026-10-30 | dev | normal | VERIFIED | Status.BLOCKED | Status.BLOCKED | 14→19 | 11700.0→15300.0 |
| O-2026-10-30-OPS | dev | operational | VERIFIED | Status.BLOCKED | Status.BLOCKED | 14→19 | 11700.0→15300.0 |
| PAYX-2026-10-26 | fresh | normal | VERIFIED | Status.VERIFIED | Status.VERIFIED | 14→18 | 11700.0→14400.0 |
| PAYX-2026-10-26-OPS | fresh | operational | VERIFIED | Status.BLOCKED | Status.BLOCKED | 14→18 | 11700.0→14400.0 |
| PEP-2026-09-04 | holdout | normal | VERIFIED | Status.BLOCKED | Status.BLOCKED | 15→15 | 12600.0→11700.0 |
| PEP-2026-09-04-AMT10 | holdout | amount_error | BLOCKED | Status.BLOCKED | Status.BLOCKED | 15→15 | 12600.0→11700.0 |
| PEP-2026-09-04-ASOF | holdout | future_asof | BLOCKED | Status.BLOCKED | Status.BLOCKED | 15→15 | 12600.0→11700.0 |
| PEP-2026-09-04-CCY | holdout | currency_error | BLOCKED | Status.BLOCKED | Status.BLOCKED | 15→15 | 12600.0→11700.0 |
| PEP-2026-09-04-EXDATE21 | holdout | date_error | BLOCKED | Status.BLOCKED | Status.BLOCKED | 15→15 | 12600.0→11700.0 |
| PEP-2026-09-04-EXDATE40 | holdout | date_error | BLOCKED | Status.BLOCKED | Status.BLOCKED | 15→18 | 12600.0→14400.0 |
| PEP-2026-09-04-EXDATE7 | holdout | date_error | BLOCKED | Status.BLOCKED | Status.BLOCKED | 15→17 | 12600.0→13500.0 |
| PEP-2026-09-04-NOPAY | holdout | missing_field | INDICATIVE | Status.BLOCKED | Status.BLOCKED | 15→15 | 12600.0→11700.0 |
| PEP-2026-09-04-OPS | holdout | operational | VERIFIED | Status.BLOCKED | Status.BLOCKED | 15→15 | 12600.0→11700.0 |
| PEP-2026-09-04-PAYDATE | holdout | date_error | BLOCKED | Status.BLOCKED | Status.BLOCKED | 15→15 | 12600.0→11700.0 |
| PG-2026-10-23 | dev | normal | VERIFIED | Status.BLOCKED | Status.BLOCKED | 16→18 | 13500.0→14400.0 |
| PG-2026-10-23-OPS | dev | operational | VERIFIED | Status.BLOCKED | Status.BLOCKED | 16→18 | 13500.0→14400.0 |
| SYY-2026-10-02 | fresh | normal | VERIFIED | Status.BLOCKED | Status.BLOCKED | 14→20 | 11700.0→16200.0 |
| SYY-2026-10-02-OPS | fresh | operational | VERIFIED | Status.BLOCKED | Status.BLOCKED | 14→20 | 11700.0→16200.0 |
| VZ-2026-10-09 | dev | normal | VERIFIED | Status.BLOCKED | Status.BLOCKED | 16→11 | 13500.0→8100.0 |
| VZ-2026-10-09-OPS | dev | operational | VERIFIED | Status.BLOCKED | Status.BLOCKED | 16→11 | 13500.0→8100.0 |
| XOM-2026-11-16 | holdout | normal | VERIFIED | Status.VERIFIED | Status.VERIFIED | 15→13 | 12600.0→8293.0 |
| XOM-2026-11-16-OPS | holdout | operational | VERIFIED | Status.BLOCKED | Status.VERIFIED | 15→13 | 12600.0→8293.0 |

## Caveats

- **The sample is not 50 independent observations.** Count the distinct
base events, not the cases: most rows are perturbations of a handful of
events. Percentages over all cases are inflated by that composition;
the REAL payer rows are the comparable ones.
- **Every split is now contaminated.** PEP, XOM, HD, AVGO and CSCO
drove rule design. Splitting by ticker prevents playbook path
memorisation, not rule tuning. FRESH was fetched as a clean split,
but rules were changed afterwards and its pass count moved, so it is
no longer a one-shot out-of-sample measurement either. A genuinely
clean number requires a new issuer batch that no rule has seen.
- **Over-abstention has two figures on purpose.** The reviewed-only one
is near-tautological: the machine attests only cases it verified, so a
case it failed never enters that denominator. The REAL upper bound
counts every blocked public dividend, and is an upper bound because
the vendor row itself is unconfirmed.
- **Truth basis.** For real claims the expected status comes from the
vendor row, which is never used as evidence. Until a human signs, a
wrong block and a wrong vendor row cannot be told apart.
- **Historical reconstruction is not operational feasibility.** The
default as-of is today, so a 10-Q filed weeks after the ex-date still
counts. The operational rows re-ask each event at its ex-date and
disallow undated web evidence; the drop there is the honest answer.
- **Modeled latency is derived from attempts**, not an independent
measurement: attempts x observed per-URL live cost. Replay CPU time is
reported separately and is HIGHER for the candidate, which parses more.
- **AF impact is illustrative.** Tax defaults to 0 and price to 100; no
withholding-rate table by country of incorporation is implemented.
- **Two correctness metrics, deliberately separate.** `Reviewed Correctness` counts only constructed + human-reviewed cases. `Evidence-reviewed Correctness` additionally counts `machine_attestation` cases, which are machine attestations against cited evidence, NOT human review. Never quote the second as if it were the first.
- **Attestation has a selection effect.** A real claim earns an `machine_attestation` label only when at least one route produced VERIFIED with checkable citations; claims where every route failed stay `pending_review` and are excluded. Both routes are examined so the label is not selected on candidate success alone, but the absolute level is still upward-biased: unreachable-evidence cases are absent from the denominator. Read the v0→v1 difference, not the level.
- **Retrieval Attempts** counts retrieval steps the policy issued, including cache reads; only deliberate skips are excluded. Counting live socket calls would score every replay run as zero.
- **Modeled live latency** sums the observed per-URL live latency (measured once during the warm phase) over the URLs each route requests. Both routes are charged the same per-URL cost, so the difference is attributable to policy. URLs with no live sample are charged a documented 900 ms default.
- **Replay CPU** is shown separately; it is parsing/verification cost, not real-world latency, and can be higher for the candidate because it reads more (and more relevant) documents.
- Correctness and abstention are computed only over labelled cases. Real vendor claims remain `pending_review` until a human confirms them against the cited evidence; the unreviewed count is disclosed above.
- Held-out issuers were never seen during playbook training, so the candidate runs cold on them.
