# US Daily Watch — 2026-12-24 (clean strict default run)

- Pool: `us-daily-watch-v1`, 218 US tickers; all 218 completed, 0 failed/timeout.
- Input: only `(ticker, 2026-12-24)`; GT-free; same-day window; strict daily capture.
- Snapshot config: no web search (then default; web search default was restored ON on 2026-12-25), exchange notices on, pypdf available.
- **Result: 0 primary events** after gates.
  - 1 raw prediction suppressed (`no_substantive_action_field`).
  - Strict capture dropped undated `ISSUER_IR` landing pages, generic IR tool
    pages, and SEC URLs whose filing date could not be proven from same-day
    deterministic capture.
- Cost: **2 model calls, 1,508 charged tokens, 0 web_search calls**; worker-time
  sum 170.9 min → **~42.7 min wall** at 4 workers; mean 47.0s/ticker,
  median 28.6s, max 256.5s.
- Webapp: `webapp/daily_data.js/json`; snapshot `summary.json`.

## Earlier web-search ablation (not primary)

The first 2026-12-24 run with web search on spent 6.37M tokens / 65.6 min and
left 86 raw predictions → 2 apparent events (RWT regular cash, UPLD delisting)
after a weak text-date trust filter. Those were old filings: RWT 8-K
`0001104659-26-134335` was filed **2026-12-03**; UPLD 8-K
`0001505155-26-000089` was filed **2026-12-09**, Form 25 on **2026-12-18**.
Their pages mention 12/24 as a future record date / last trading date. They
are now rejected; the clean strict run above is the supported snapshot.
