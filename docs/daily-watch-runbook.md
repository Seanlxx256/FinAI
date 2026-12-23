# Daily CA Watch Runbook

## What it does
`tools/ca_daily_watch.py` discovers new corporate-action events from **ticker + as-of date only**
(no supplied announcement date / family): scans the as-of window for
1. SEC event filings (8-K/8-K/A/425/S-4/10-12B/10-12B/A) and
2. issuer Q4 press releases via the auto-discovered registry (`ir_merged.json`),
classifies the family, groups documents (same family within 7 days), sets the anchor
to the earliest disclosure date, runs LLM family arbitration + global field verification
(mini, sol escalation), writes to the evidence ledger, and emits a daily digest.

## Incremental checkpoints
- Per-ticker watermark row in `checkpoints` (`source='daily_watch'`):
  `sec_seen[]`, `q4_seen[]` (URL watermarks, last 500 each), `processed_events[]`,
  `last_filed`, `last_release`, `as_of`.
- On the next run, documents/releases already seen are **skipped** before extraction;
  only new URLs are processed and appended to the watermarks. Ledger `event_key`
  dedupe (same ticker+family within 10 days) still applies, so a re-run is idempotent:
  no new event, no new version, no extra observations.
- Use `--full-scan` to ignore watermarks and re-read the whole window.
- `--as-of` marks the run's knowledge cutoff; window = `[as-of - lookback-days, as-of]`
  (default lookback 7). Run daily with the current date; overlap catches late-indexed filings.

## Commands
```bash
set -a; . ./.env.ca-evidence; set +a
python3 tools/ca_daily_watch.py --tickers BMY,AXP --as-of 2026-12-16 --lookback-days 7 \
  --ledger data/ca_ledger/ledger.sqlite --digest-dir data/daily_watch
# or wrapper:
bash tools/run_daily_watch.sh --tickers BMY,AXP --as-of 2026-12-16
```
- Outputs: JSONL per run (`--out`), digest `data/daily_watch/<as_of>-<run_id>.{md,json}` + `latest.md`,
  ledger rows (`documents`, `observations`, `events`, `event_versions`, `changes`, `checkpoints`).
- `--rules-only` disables LLM; `--full-scan` ignores watermarks; `--no-digest` skips digest.

## Cron example (weekdays 07:05 Asia/Shanghai)
```cron
5 7 * * 1-5 cd /Users/slxx256/Desktop/QIS/runs/model-local/combined-ca && \
  set -a && . ./.env.ca-evidence && set +a && \
  bash tools/run_daily_watch.sh --as-of "$(date +\%F)" >> data/daily_watch/cron.log 2>&1
```
(Default tickers = the 46-name JGLO watchlist; override with `--tickers`.)

## Demo results (2026-12-16, ledger in `reports/daily-watch-demo-2026-12-16/`)
| Run | Ticker / as-of | Result | Incremental |
|---|---|---|---|
| axp1 | AXP 2026-09-29 | `AXP|2026-09-28` CASH_DIVIDEND (0.95 / record 2026-10-09 / pay 2026-11-10) v1 | 0/0 |
| axp2 | AXP 2026-12-05 | `AXP|2026-12-03` CASH_DIVIDEND (0.95 / 2027-01-08 / 2027-02-10) v1; board-election release skipped as non-material OTHER | 0/0 |
| axp3 | AXP 2026-12-05 (rerun) | 0 events / 0 changes | **skipped 2 SEC + 2 Q4** |
| bmy1 | BMY 2026-09-17 | `BMY|2026-09-16` CASH_DIVIDEND (0.63 / 2026-10-02 / 2026-11-02) v1 (Q4 auto entry) | 0/0 |
| bmy2 | BMY 2026-09-17 (rerun) | 0 events / 0 changes | **skipped 2 Q4** |
| crwd1 | CRWD 2026-06-04 | `CRWD|2026-06-03` STOCK_SPLIT (4-for-1 + dates) v1 | 0/0 |

Ledger totals: 4 events, 4 versions, 4 changes, 21 observations; all events `announced`.
- AXP 2026-12-03 also had "American Express Elects Kathryn A. Mikells to Board of Directors";
  rule classifier initially flagged it, LLM arbitration returned OTHER, and the watcher now
  skips non-material OTHER (no buyback/tender/delisting/rights plan/etc.) — recorded in notes
  as `other_non_material_skipped:AXP|2026-12-03`.
- Event-key collision handling: same ticker+date with a different family gets
  `TICKER|DATE|FAMILY` instead of mutating the existing event (fixed after first demo
  showed a board notice turning a dividend event into v2).

## Known limits / next
- Q4 API still returns the full year per host (client-side window/seen filter); SEC
  `documents_for` scans the lookback window and filters seen docs. Watermarks cut extraction,
  not every network call yet.
- Completion 8-K 2.01 updates existing announced events; pure completion without an event is
  noted and skipped.
- Digest does not yet include per-run LLM cost/tokens (available in verification detail);
  add to `run_finish` / digest when wiring cost accounting.
- Not yet scheduled by OS/cron on this host; wrapper + cron example ready.
