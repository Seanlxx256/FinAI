# Agent daily acquisition for 2026-12-23

Full 218-ticker daily collection with deepseek-v4.1-flash. This is the agent run output, including recovery of 62 tickers affected by Python SEC TLS errors. Successful earlier ticker results were reused. SEC collection now uses the existing verified Windows-native transport on Windows. Issuer and robots policies are preserved.

- 218/218 workers completed, zero worker failures.
- 22 raw predictions; 5 suppressed by the existing substantive-field gate.
- 17 retained observations across 9 tickers.
- These are unreviewed candidate observations, not 17 confirmed corporate actions.
- Agent values are preserved. Known extraction issues are visible, including BHR annualized 0.12 interpreted as a payment amount (quoted monthly amount 0.01).
- Candidate observations are displayed on the website. The calendar has a default-enabled Show unreviewed agent candidates switch.
- Unreviewed candidates remain ineligible for checked export and price adjustment.
- OpenAI web-search was unavailable under the DeepSeek configuration.
- COMPLETE denotes worker execution, not exhaustive source access or event accuracy.
- Final regulator diagnostics have 259 OK attempts and 2 cache hits. Remaining issuer restrictions are listed in source-failures.json.
- The previous 2026-12-24 snapshot remains available and is still the latest session date.

The original summary and audit preserve the run result. The publication snapshot in reports/ca-daily/2026-12-23 adds quality notes and candidate flags without changing extracted fields. PAUSED.md records an earlier local checkpoint; this README describes the publication behavior.
