# Daily Watch and adjustment review

Run from the repository root. Use the Python environment configured for the CA workflow.

```
python tools/serve_ca_daily.py --model-env .env.ca-evidence
```

Open http://127.0.0.1:8765/daily.html. A saved date reads the local bundle. Choose a query date, optionally enter a watchlist ticker, and confirm collection to run a new search. A blank ticker requests the entire pool and may incur substantial model and search costs. Single-ticker results are isolated in runs/ca-daily/queries and shown as previews. A full successful run rebuilds local data. GitHub Pages can only read published data.

For historical ingestion use `python tools/run_ca_daily_batch.py --as-of YYYY-MM-DD --force` for each missing session. Use `--model-env PATH` if the file is elsewhere. To rebuild existing snapshots without acquisition run `python tools/build_daily_webapp.py`. The default includes the complete available archive. Avoid --limit for production bundles. The last completed US session is the CLI default. Daily Watch only knows what has been collected.

Lookforward includes the selected date, excludes later observations, and uses complete sessions for the selected basket. A missing date has no announcement count. Earlier observations can still supply a schedule. An exact milestone date overrides the window. The pool includes tickers without known milestones. Explicit cancellations remove the matching event key. Different announcement keys require human reconciliation. A same-day rerun replaces that day's snapshot.

Desk dates use ex-date, market effective date or split effective date. Missing required terms or no adjustment date block review export. Review all terms against the underlying source before checking. Browser-local notes and checked rows are an aid to review. They do not authorize downstream processing, implement shared signoff or send orders. Historical benchmark filters do not change the daily pool. Review exports include only checked rows in the current desk view.

For incremental coverage, preview missing exchange sessions with
`python tools/backfill_ca_daily.py --start 2026-12-01 --end 2026-12-24`.
Use `--overlap 1` for one additional recent rescan. Only `--execute` starts
collection. Each selected day runs the entire watchlist. An incomplete day
stops the run and remains eligible for retry. No publishing is performed.

The calendar carries absent fields on a unique, unchanged event key, shows
their observation dates and keeps the original evidence in history. Explicit
nulls or new statuses supersede prior values. Conflicts block desk export.
Ambiguous multi-leg events and different keys require separate investigation.
