# US Daily Watch — 2026-12-24 (first full 218-ticker run)

- Pool: `us-daily-watch-v1`, 218 US tickers; all 218 completed, 0 failed/timeout.
- Input: only `(ticker, 2026-12-24)`; GT-free; same-day window.
- Raw predictions: 86 across 20 tickers.
- After gates: **2 primary events**
  - RWT — REGULAR_CASH_DIVIDEND — SEC 8-K (via web search); $0.02, record
    2026-12-24, payable 2026-12-31, ex-date 2026-12-24 (T+1 derived).
  - UPLD — DELISTING — SEC 8-K (via web search); Nasdaq, last trading
    2026-12-24, effective 2026-12-28.
  - 84 suppressed: 55 no substantive action-specific field; 29
    untrusted/generic source (IR tool/landing pages, old SEC accessions, etc.).
- Cost: 748 model calls, 6,367,885 charged tokens (963 web_search tool calls),
  worker-time sum 262.3 min → ~65.6 min wall at 4 workers, mean 72.2s/ticker.
  172/218 tickers triggered web search (157 did all 3 queries with 0 selected
  docs). This is why web search is now opt-in for full-pool daily runs and a
  candidate/budget gate is the next loop task.
- Snapshot: `summary.json`; webapp: `webapp/daily_data.*`; report:
  `docs/ca-daily-watch-us-218-20261225.md`.
