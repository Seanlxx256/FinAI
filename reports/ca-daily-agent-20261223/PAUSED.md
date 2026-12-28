# Paused daily acquisition checkpoint

- Query date: 2026-12-23.
- Universe: 218 US tickers. All workers completed, zero worker failures.
- Configured model: deepseek-v4.1-flash. OpenAI web-search fallback unavailable.
- Raw predictions: 22. Suppressed by the existing substantive-field gate: 5.
- Retained candidate observations: 17 across 9 tickers.
- All 17 candidates have publication_review_required and calendar_excluded set.
- These are candidate observations, not 17 confirmed corporate actions.
- Known quality issues include BHR annualized amount 0.12 interpreted as per-payment amount (quoted monthly amount 0.01), merger target 'December', boilerplate delisting and historical actions resurfacing.
- Source transport recovery: 62 SEC TLS-failed ticker results were backed up and retried. Final SEC diagnostic attempts contain 259 OK and 2 CACHED, with no remaining SEC error outcomes.
- Issuer access restrictions remain in source-failures.json. Counts describe request attempts, not unique stocks or sites.
- Existing 2026-12-24 snapshot retained. Webapp latest_session remains 2026-12-24.
- Local source/data/calendar changes are saved but uncommitted and unpublished.
- No further acquisition or publication should start merely because this checkpoint exists.

Files
- Original run summary: reports/ca-daily-agent-20261223/2026-12-23/summary.json
- Publication-gated snapshot: reports/ca-daily/2026-12-23/summary.json
- Audit: reports/ca-daily-agent-20261223/audit.json
- Access failures: reports/ca-daily-agent-20261223/source-failures.json
- Detailed outputs and backed-up failed attempts: runs/ca-daily/us-daily-watch-agent-20261223/
- Local webapp bundle: webapp/daily_data.json and webapp/daily_data.js

Next work
1. Review 17 candidates against official documents; preserve original agent output.
2. Correct general extraction and relevance issues, then retest affected tickers on 2026-12-23.
3. Separate confirmed observations, rejected false positives and unresolved candidates.
4. Rebuild local snapshot and validate calendar, evidence, source coverage and quality gates.
5. Commit and publish after quality review, keeping unresolved records out of the forward calendar.
