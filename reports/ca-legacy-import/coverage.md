# Imported CA data coverage

This archive connects existing records to Daily Watch. It does not create new full-pool coverage.

| Dataset | Kind | Tickers | Events | Versions | Checks | Cutoffs |
|---|---|---|---:|---:|---:|---|
| Legacy CA evidence ledger | historical_benchmark | AMD, AMZN, ANET, APH, AVGO, AZO, BURL, CRWD, GOOGL, JNJ, MMM, MSFT, NVDA, PLTR, TSLA, WDC | 20 | 24 | 0 | 2026-12-15 |
| Legacy daily watch | historical_replay | AXP, BMY, CRWD | 4 | 4 | 6 | 2026-06-04, 2026-09-17, 2026-09-29, 2026-12-05 |
| BGSF lifecycle checks | lifecycle_validation | BGSF | 4 | 5 | 7 | 2025-09-11, 2025-09-12, 2025-09-16, 2025-09-17 |
| FF lifecycle checks | lifecycle_validation | FF | 2 | 3 | 2 | 2024-03-14, 2024-03-15 |
| ABIO lifecycle checks | lifecycle_validation | ABIO | 4 | 5 | 12 | 2024-08-16, 2024-08-23, 2024-08-27 |
| SIGA lifecycle checks | lifecycle_validation | SIGA | 1 | 2 | 2 | 2024-03-12, 2024-03-13 |
| ORI lifecycle checks | lifecycle_validation | ORI | 1 | 2 | 6 | 2025-12-12, 2025-12-17 |
| GNTY lifecycle checks | lifecycle_validation | GNTY | 2 | 2 | 2 | 2025-09-17 |
| COST lifecycle checks | lifecycle_validation | COST | 2 | 3 | 2 | 2026-11-10, 2026-11-11 |
| ETD lifecycle checks | lifecycle_validation | ETD | 1 | 2 | 3 | 2024-07-31, 2024-08-02 |
| LQR lifecycle checks | lifecycle_validation | LQR | 1 | 1 | 11 | 2024-02-02 |

27 unique tickers, 42 dataset-scoped event identifiers and 53 saved versions. Event identifiers across datasets may refer to the same economic event. There are 53 check executions, including repeat legacy checks.

The lifecycle archive contains 9 target scenarios, 18 stored event identifiers (including incidental detected actions), 25 versions and 47 checks. These counts do not change the 9-case evaluation denominator.

The legacy daily archive contains 3 tickers (AXP, BMY, CRWD), 4 event identifiers and 6 runs across 4 cutoff dates. Each run uses a 7-day lookback. The old evidence ledger contains 16 tickers, 20 event identifiers, 24 versions and 272 documents from historical benchmark runs. Its availability date is the recorded day, 2026-12-15; it is not backdated to original announcement dates.

Daily execution coverage contains two completed 218-ticker sessions on 2026-12-23 and 2026-12-24. The 2026-12-23 DeepSeek run contains unreviewed candidates and is not a confirmed-event accuracy result. A query with no stored observation is unknown coverage, not a verified absence of corporate actions.

Earlier repetitions and obsolete experiment directories are excluded. Sources are selected explicitly in tools/import_ca_legacy.py. GT files are not imported as observations.
