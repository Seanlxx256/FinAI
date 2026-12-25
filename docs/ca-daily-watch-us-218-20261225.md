# US Daily Watch — frozen 218-ticker pool (2026-12-25)

## Goal and scope

Once per US session, monitor the frozen **218 US tickers** with completed US
work in this repo, discover that session's corporate actions, verify them with
the current blind CA loop, and publish a Daily Watch view in the static webapp
(GitHub Pages).

- **Universe:** `data/watchlists/us-daily-watch-v1/universe.txt` (218 unique US
  tickers; includes JGLO-46 and the 20 auxiliary US names). Not just 46.
- **Input per ticker:** `(ticker, US session date)` only. No GT, family,
  announcement-date hint, answer URL, or offline repair.
- **Primary view:** new announcements observed in the US session.
- **Secondary view:** ex-date / record / payment / effective dates in the next 45 days.
- **Not in scope here:** Canada, AU/HK, benchmark accuracy claims.

## Files

| File | Purpose |
|---|---|
| `data/watchlists/us-daily-watch-v1/` | frozen pool + provenance manifest |
| `tools/build_us_daily_policy.py` | builds the GT-free 218-issuer policy/runtime |
| `config/ca-daily-us-218-v1/policy.json` | frozen issuer CIK/name/hosts + official source policy |
| `config/ca-daily-us-218-v1/runtime.json` | budgets, schedule definition, notes |
| `tools/run_ca_daily_batch.py` | coordinator + per-ticker worker (GT-free daily run) |
| `tools/run_ca_daily_batch.sh` | Tue–Sat cron/launchd wrapper |
| `tools/build_daily_webapp.py` | builds `webapp/daily_data.{json,js}` from `reports/ca-daily/*/summary.json` |
| `webapp/daily.html`, `webapp/daily.js` | Daily Watch page (separate from benchmark view) |
| `config/ca-daily-us-218-v1/com.finai.ca-daily.plist.template` | launchd template |
| `tools/install_ca_daily_launchd.sh` | renders/install the LaunchAgent (optional `--load`) |
| `reports/ca-daily/<YYYY-MM-DD>/summary.json` | daily snapshot (written by batch) |

## How a daily run works

1. Determine `as_of`: last completed US/Eastern weekday session at run time
   (`latest_us_session`); override with `--as-of`.
2. Load the frozen 218-ticker pool and policy.
3. Spawn up to 4 isolated worker subprocesses (shared source cache, per-ticker
   output/logs) calling the current `_run_one_task` with a one-day task:
   `ticker`, `announcement_date=as_of`, `window=[as_of, as_of]`.
   - current loop settings: pypdf, exchange-notice recovery, 8 model calls /
     60k tokens / 4 actions / 2 plans / 30s per ticker. Web-search fallback is
     **on by default** for empty captures; use `--no-web-search` for ablation.
   - no GT manifest or reference IDs are involved.
4. Reduce predictions into a daily snapshot:
   - primary `events`: predictions with at least one action-specific
     substantive field (e.g. dividend amount/date, split ratio, merger target or
     terms); predictions without such a field are kept in `suppressed_events`
     for audit, not shown as primary rows.
   - `change`: `NEW` / `UPDATED` / `UNCHANGED` by comparing event_key & fields
     to the latest previous snapshot; `first_seen` is preserved.
   - `upcoming`: dates in fields lying in `[as_of, as_of+45d]` → secondary view.
   - `per_ticker`: COMPLETED / FAILED / TIMEOUT; `status` is `COMPLETE` only
     when the full 218 pool was attempted and all workers completed; subsets are
     labelled `SAMPLE`, failures `PARTIAL`.
5. Write `reports/ca-daily/<as_of>/summary.json` and `reports/ca-daily/latest.json`;
   rebuild `webapp/daily_data.js/json` unless `--no-webapp`.
6. Snapshot history is kept under `reports/ca-daily/` and the Daily Watch page
   can select dates.

## Commands

```bash
cd /Users/slxx256/Projects/FinAI

# dry-run
python3 tools/run_ca_daily_batch.py --dry-run

# targeted smoke (3 known events on 2026-10-22)
python3 tools/run_ca_daily_batch.py --as-of 2026-10-22 \
  --tickers NEE,SCHW,WDC --workers 3 \
  --run-root runs/ca-daily-smoke/us-daily-watch-v1 \
  --snapshot-dir /tmp/ca-daily-smoke --no-webapp

# full 218 run (example date; writes reports/ca-daily + webapp daily data)
python3 tools/run_ca_daily_batch.py --as-of 2026-12-24 --workers 4

# rebuild Daily Watch data from existing snapshots
python3 tools/build_daily_webapp.py
```

## Scheduling

- Intended schedule: **Tuesday–Saturday 09:30 Asia/Shanghai** = Monday–Friday
  US sessions at ~21:30 ET (EDT) / 20:30 ET (EST), after US close and after-hours
  releases. `--as-of` is computed in `America/New_York`, with NYSE-style US
  holidays skipped (`us_market_holidays`).
- `tools/run_ca_daily_batch.sh` guards Tue–Sat (override with `CA_DAILY_FORCE=1`).
- macOS: `bash tools/install_ca_daily_launchd.sh --load` installs
  `~/Library/LaunchAgents/com.finai.ca-daily.plist`; logs go under
  `runs/ca-daily/us-daily-watch-v1/logs/`.
- **Current host status (2026-12-25):** the repo was relocated from
  `~/Desktop/QIS/runs/model-local/combined-ca` to **`~/Projects/FinAI`** and the
  LaunchAgent was reinstalled for the new path. A kickstart now succeeds
  (`last exit code = 0`; cached 2026-12-24 run rebuilt 218/218, 0 events). The
  agent runs `/Library/Frameworks/Python.framework/Versions/3.14/bin/python3
  /Users/slxx256/Projects/FinAI/tools/run_ca_daily_batch.py --workers 4` with
  `WorkingDirectory=/tmp` and a daily 09:30 schedule; no Full Disk Access grant
  is needed once the repo is outside Desktop. The old Desktop worktree and its
  older 16G run cache were deleted after verification; only its tracked
  history remains in the new repo and on GitHub.
- Cron alternative: `30 9 * * 2-6 cd <repo> && bash tools/run_ca_daily_batch.sh`.
- **Known MVP gaps:** no cross-day event ledger is merged yet (snapshots compare
  event keys/fields; follow-up updates need the shared ledger later).
- **Measured cost gate (2026-12-24 web-search ablation):** web-search fallback
  triggered in 172 of 218 tickers (157 did all three queries and selected 0
  docs), 963 web_search tool calls, 748 model calls and **6,367,885 charged
  tokens** for a 65.6-minute wall. Most of this is empty-capture web search.
  After a strict-capture + date-fix iteration, the clean run without web search
  cost **2 model calls / 1,508 tokens, 0 web-search calls, ~42.7 min wall**
  (218/218 completed, 0 primary events).
  The batch CLI and scheduler wrapper briefly defaulted to no web search after
  this measurement. On 2026-12-25 the default was **restored to web search ON**
  after review (a no-web 3-case smoke got 2/3 vs 3/3 with web search; 209
  baseline 206→209). `--no-web-search` remains for controlled ablation. The
  2026-12-24 snapshot was produced under the earlier off default; without a
  candidate/budget gate a full pool run still has the measured cost above.

## GitHub Pages

- Daily data must be in `webapp/` (`webapp/daily_data.js/json`, page/JS) because
  `.github/workflows/deploy-webapp.yml` triggers only on `webapp/**` changes.
- After a daily run, commit `reports/ca-daily/<date>/summary.json`,
  `webapp/daily_data.*`, `webapp/daily.html`, `webapp/daily.js` (and pointer if
  needed) and push `codex/combined-ca`; Pages deploys automatically.
- **Live URL:** <https://seanlxx256.github.io/FinAI/daily.html> (also linked from
  the benchmark page header). Verified HTTP 200 and `daily_data.json` latest
  session 2026-12-24 after the `893b2fdeb` deploy.
- `git push` succeeds from the launchd/escalated context using the configured
  keychain credential (normal sandboxed workspace shell may still lack
  keychain access). The LaunchAgent's `--publish` path was verified end-to-end;
  no manual push is needed for daily snapshots.
- The Daily Watch page is separate from `webapp/data.json` (209/229 benchmark)
  and does not alter benchmark rows or tests.

## Validation so far (2026-12-25)

- Pool: **218** unique US tickers; policy has CIK for 215 (3 missing:
  JMG, MAMK, TCGL), approved hosts for 86; runtime may resolve identities.
- 3-ticker known-event smoke (2026-10-22, NEE/SCHW/WDC): **3/3 events** found in
  44.9s with 3 workers (all REGULAR_CASH_DIVIDEND; sample snapshot).
- 4-ticker no-event smoke (2026-12-24, AAPL/JNJ/KO/XOM): 4/4 completed, 0
  substantive events; 3 raw low-evidence predictions (JNJ split, KO cash,
  KO merger) were suppressed by the substantive gate. Wall 168s (max worker),
  web-search fallback ran for AAPL/XOM.
- **Clean strict default full run (2026-12-24):** 218/218 completed,
  0 failed/timeout; 1 raw prediction → **0 primary events** after gates;
  2 model calls / 1,508 tokens / 0 web_search calls; worker-time sum 170.9 min
  → ~42.7 min wall at 4 workers; mean 47.0s/ticker. Snapshot:
  `reports/ca-daily/2026-12-24/summary.json`; webapp data rebuilt.
- **Strict date fix:** an earlier web-search full run produced 2 apparent
  events after a weak text-date gate: RWT (regular cash) and UPLD (delisting).
  Checking SEC submissions showed they were old filings (RWT 8-K filed
  2026-12-03; UPLD 8-K 2026-12-09 / Form 25 2026-12-18) whose text mentions
  12/24 as a future record/last-trading date. The strict daily path now rejects
  undated `ISSUER_IR` pages, generic IR tool/stock pages, and web-selected SEC
  URLs unless the filing date is proven by same-day deterministic capture.
- Strict 3-ticker known-event smoke (2026-10-22, NEE/SCHW/WDC) still returned
  3/3 events; 4-ticker no-event smoke (2026-12-24, AAPL/JNJ/KO/XOM) returned
  0 predictions / 0 model calls in 64s after strict capture (previous noisy run:
  168s, 3 false predictions).
- Tests: `python3 -m unittest tests.test_ca_daily_batch tests.test_ca_web_fallback`
  and the full suite must stay green.
- Added an NYSE-style regular-holiday calendar (MLK/Presidents/Good Friday/
  Memorial/Juneteenth/Independence/Labor/Thanksgiving/Christmas, observed
  dates) so a 09:30 run on a holiday resolves to the previous US session.
- After relocating the repo to `~/Projects/FinAI`, the LaunchAgent kickstart
  succeeded end-to-end with `--publish` (`last exit code = 0`; snapshot +
  webapp data rebuilt; commit `893b2fdeb` pushed; GitHub Actions deploy
  succeeded; live `/daily.html` HTTP 200). Daily 09:30 launchd execution is now
  operational on this host; the per-session model run begins at the next
  scheduled time (2026-12-26 09:30 Asia/Shanghai resolves the Christmas holiday
  to the 2026-12-24 session).
- **Known operational limits:** web search is default-on (--no-web-search
  opt-out); full-pool web search was measured at 6.37M tokens, so a
  candidate/budget gate is still needed; the scheduler reruns the same cached
  session if
  kickstarted again; cross-day event ledger is still snapshot-comparison only;
  the old Desktop worktree was deleted on 2026-12-25 after verifying the new
  repo, scheduler, auto-publish and live Pages page. The parent Desktop `QIS`
  main worktree (with unrelated uncommitted main changes/stashes) was left
  untouched.
