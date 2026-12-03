# US cash dividend acceptance evidence

This is the one-hour local acceptance run of December 3, 2026. The [module report](../../../implementation_handoff/operating_guide/11-us-cash-dividend-acceptance.md) explains the results and outstanding work.

| Record | What it measures |
|---|---|
| [Source requests, first slice](first-replay/refill-results.json) and [second slice](dated-archive/refill-results.json) | Reservations, host stops, response status, hashes and outcomes of the two bounded live collection slices |
| [Independent source inventory](independent-review/unsigned-inventory.json) | 72 unsigned source packets, the SEC filing inventory, issuer archive URLs and hash-checked snapshot locations. The cache slot indexes the ordered list at the top. Reviewers may contribute additional permitted official material |
| [8-K acquisition queue](filing-recovery-queue.json) | All 33 registered 8-K filings with accession, SEC filing index URLs, primary URL and matching issuer mirror pins. The four missing even a directory table observation come first. Prior rendered directory observations and pinned originals have separate fields |
| [Window coverage](acceptance-windows/coverage.json) and [discovery ledgers](acceptance-windows/batches.json) | Per-window execution, source coverage, independent reference status and candidate handling. Each SQLite ledger carries its own verifiable audit chain |
| [Vendor claim decisions](operational-claims/results.json) and [independent scoring](operational-claims/claim-score.json) | Normal operational entry point exercised on dated public snapshots. Raw inputs for blinded claim evaluation are kept in the ignored local run directory named in the [scope index](operational-claims/blind-index.json) |
| [Archive reader trials](reader-results/) | Offline PDF and HTML diagnostics. The generated image-only PDF and inline-script page are marked synthetic. The issuer captures and the EOG PDF are official material |
| [Extraction comparison](extraction-regression.json) and [experience proposals](experience-candidates.json) | Recomputed rule performance and historical model output on the same 36 documents. Proposals use calibration documents, pinned spans and distinct document hashes |
| [Monitor and downstream drill](operations-drill.json) and [Web acceptance](dashboard-smoke.json) | Interrupted synthetic scheduling, exact-revision delivery, recovery after receipt-before-ack, current decision listing and case details |
| [Future registration](future-registration.json) | Pre-registered US windows, archive sources and the early execution guard |
| [Regression summary](validation.json) | Python runtimes, tests, audit checks and acceptance artifact hashes |

## Reproduce from the repository root

The first two commands read local caches and create new experiment directories. They do not contact a source or a model. Supply a new name for each experiment. The proofs that depend on local private inputs require those inputs to be present.

```sh
python3 runs/module-acceptance/us-hour-20261203/replay_windows.py independently-replayed-windows
python3 runs/module-acceptance/us-hour-20261203/replay_claims.py independently-replayed-claims
python3 runs/module-acceptance/us-hour-20261203/verify_operations.py
python3 cli.py us-batch --db runs/module-acceptance/us-hour-20261203/acceptance-windows/early.sqlite report
python3 -m unittest discover -s tests -q
```

The [system Python log](regression-logs/system.txt) and [bundled runtime log](regression-logs/bundled.txt) retain the original unittest summaries. The verifier reopens both batch ledgers, recomputes the coverage score, reads all pinned source versions, and checks the frozen claim scope and delivery counts.

```sh
evidence=runs/module-acceptance/us-hour-20261203
python3 "$evidence/validate_acceptance.py" "$evidence/regression-logs/system.txt" "$evidence/regression-logs/bundled.txt"
```

Inspect live collection plans with `us-refill --batch DB`. Live retrieval requires `--fetch`, an output directory and positive budgets. Supply prior capture ledgers with `--previous-capture` when expanding a plan. The current trusted snapshot, source URL and SHA bind offline renderer hints. Only same-host announcement links may enter the next plan.

To use a private local model, configure the existing model environment in the worker that owns the budget. This acceptance run made zero new provider calls. Historical provider token counts remain associated with the original recorded calls.

## Independent review and operations

- Prepare inventories with `us-coverage packets`. Review official source records, file corrections or gaps, and submit a complete answer using `us-coverage sign` and one or more `--cache` arguments. The protected local reviewer roster controls signing. The unsigned inventory contains no expected event labels.
- Use `decision-assurance freeze` to fix current claim revisions. An enrolled reviewer independently records expected status with source URLs, hashes, field comparisons and exact quoted spans. Use `decision-assurance sign` with a separate reference database, then `decision-assurance score`. An empty denominator yields a null rate. Business independence additionally depends on who performs the review and the material they see.
- Use `monitor-queue --root ROOT health` to inspect active securities, queue age, recent service times and shared provider reservations. Use `decision-ops --db JOURNAL deliver --consumer NAME --sink TARGET.sqlite` for the local reference receiver. Previously held or superseded records retain their own revision numbers.
- Use `source-review ocr` or `source-review render` with `--cache`, `--url`, `--sha256` and `--output`. OCR additionally accepts `--page`. Apple Vision requires macOS and Swift. Offline rendering requires Node.js, Playwright and Chromium; an operator may use `NODE_PATH` and `CA_EVIDENCE_CHROMIUM` to identify an installed runtime. Reader output stays in the review path.
- Inspect repeated work using `experience-candidates --trace TRACE --cache CACHE`. Proposals include distinct source hashes and exact spans. Activation of an operational review policy is a separate enrolled-reviewer action with positive and negative validation examples.
- Inspect a signed source's expired database bodies with `us-dividends --db STORE purge-expired`; supply `--audit-cache` and optional `--audit-parsed` for residual copies in those specific directories. The filesystem inventory is read-only. Publishing a source requires source-specific rights.

The `probe`, `trust-probe` and `official-capture` records describe transport diagnosis before the verified system trust store was used. The first post-refill replay exposed the historical pagination regression. Intermediate traces retain the outcomes observed under those earlier builds.
