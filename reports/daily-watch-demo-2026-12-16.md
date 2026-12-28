# Daily CA watch — incrementality demo (2026-12-16 01:20–01:25)

Executed with `tools/ca_daily_watch.py` (LLM family + verification, mini default) against a shared ledger:
`reports/daily-watch-demo-2026-12-16/ledger.sqlite`; digests + JSONL copied alongside.

## Sequences (evidence: `reports/daily-watch-demo-2026-12-16/`)
1. **AXP** as-of 2026-09-29 (lookback 7) → `AXP|2026-09-28` CASH_DIVIDEND v1: amount 0.95, record 2026-10-09, payment 2026-11-10 (Q4 + SEC; `event.created`).
2. **AXP** as-of 2026-12-05 → new `AXP|2026-12-03` CASH_DIVIDEND v1: 0.95 / 2027-01-08 / 2027-02-10; board-election release skipped (`other_non_material_skipped`).
3. **AXP** as-of 2026-12-05 rerun → 0 new events, 0 changes; **skipped 2 SEC + 2 Q4** watermarked docs.
4. **BMY** as-of 2026-09-17 → `BMY|2026-09-16` CASH_DIVIDEND v1 (0.63 / 2026-10-02 / 2026-11-02; auto Q4 `news.bms.com`).
5. **BMY** rerun → 0 new events; **skipped 2 Q4**; version stays v1.
6. **CRWD** as-of 2026-06-04 → `CRWD|2026-06-03` STOCK_SPLIT v1 (4-for-1 + record/effective/market/legal dates; SEC 8-K).
- Ledger: 4 events / 4 versions / 4 changes / 21 observations; checkpoints hold URL watermarks + processed events.
- Note: first demo exposed two bugs now fixed in `ca_daily_watch.py`: (a) board-election OTHER release mutated a dividend event key to v2 → event_key collision disambiguation + non-material OTHER filter; (b) digest files overwritten on rerun → run-id-suffixed digest + `latest.md`.

## Code/docs
- `tools/ca_daily_watch.py` (incremental watermarks, event-key collision fix, non-material OTHER skip, digest builder, run-id digest files)
- `tools/run_daily_watch.sh` (cron-ready wrapper; cron example in `docs/daily-watch-runbook.md`)
- `tests/test_daily_watch.py` (+ incremental/digest tests)
