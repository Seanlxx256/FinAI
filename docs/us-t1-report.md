# US dividend business-date report

After a monitor tick, generate a report for the previous completed U.S. market session. Pass the market date explicitly so the scheduler can apply its exchange calendar.

```bash
python3 cli.py us-t1 --monitor-root runs/us-monitor --source OFFICIAL_SOURCE_ID --day 2026-12-03
```

Use the monitor's registered official source ID and output directory. The command reads the existing SQLite store and writes JSON to standard output. Set `--as-of` to a timestamp with a timezone for an auditable replay of the evidence published and observed by that time. The existing `python3 -m d2d.us_t1 --database ...` entry point also works.

- `announced` lists first announcements published on the target date in New York. Each row retains the original terms and identifies any newer current version.
- `due` lists ex-dates and scheduled payment dates on the target date.
- `watchlist` lists future ex-dates and payment dates from the latest eligible announcement.
- `changes` identifies cancellations and date amendments affecting the target day. It includes the previous version's terms and source link when available.
- `review` lists missing business dates and unresolved revision conflicts. A conflicting event stays out of the due list and watchlist.

The report includes the source event ID, document URL and hash, version and publication timestamps when available. `official_date` reflects terms from the selected official source. Confirmation of cash receipt requires settlement evidence. Empty lists describe that source and cutoff. The report records `coverage: not_established`; coverage and model usage are available in the monitor's operational reports. Use `ca-history --signed-store` when the consumer requires independently signed versions.

This report follows the existing US-DIST cash dividend contract.
