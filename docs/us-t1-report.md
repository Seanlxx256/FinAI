# US dividend reports and official event exports

The T−1 report, signed history and official event export use the same release decision for each dividend. A version needs an official source document bound to its URL and hash, reviewed field references, and an authorized signoff on that version. An open revision conflict holds the affected dividend for human review. Other distributions in the same disclosure can still be released. An unsigned correction withholds the previous head. A signed cancellation remains available as a cancellation.

Pulling the branch synchronizes code and test fixtures. To reproduce a private monitor report on another machine, separately provision the authorized event store and its matching pinned source snapshots. New signoffs record the snapshot directory relative to the database. Preserve this layout when moving the store. For a legacy database the reader also checks a sibling `snapshots/` directory. An enrolled reviewer can bind a moved snapshot directory by replaying the identical prior signoff with `us-dividends --db FILE sign-discovery SUBMISSION --cache DIRECTORY`. Keep the relative layout of the event store and its authorized snapshot directories. If a cache moved, the enrolled reviewer can replay the same signed submission with `us-dividends sign-discovery` and the restored `--cache`. This registers the new path only after authenticating the original bytes. An expired retention authorization still blocks reading those bytes. A database copy alone can contain signatures and URLs without any retrievable original. Missing, corrupted or expired evidence prevents formal release, including on a historical replay.

## Daily report

Select the previous completed US market session using the applicable exchange calendar. Pass that market date explicitly. Use a fixed, timezone-aware cutoff when saving a report for later comparison.

```bash
python3 cli.py us-t1 --monitor-root runs/us-monitor --source OFFICIAL_SOURCE_ID --day 2026-12-03 --as-of 2026-12-04T08:00:00-05:00
```

The default is the formal report. Its event sections cover first announcements on the New York market date, ex-dates and scheduled payment dates, future dates, and changes affecting the target date. A scheduled payment date does not establish cash receipt. Held event terms stay out of these formal sections. The review section identifies records that need attention. Review entries cannot be published as event rows.

Use `--operational` to inspect source-reported dates for triage, including records that have not met the release requirements. This is a separate operational view. Use `us-event-export` for a downstream feed. Both location options, `--database FILE` and `--monitor-root DIR`, are read-only. The existing `python3 -m d2d.us_t1` entry point also works.

## Signed history and export

```bash
python3 cli.py ca-history --signed-store runs/us-monitor/events.sqlite --known-at 2026-12-04T08:00:00-05:00
python3 cli.py us-event-export --monitor-root runs/us-monitor --source OFFICIAL_SOURCE_ID --as-of 2026-12-04T08:00:00-05:00
```

The signed history view supports the usual date, ticker and scope filters. Its default event query omits withdrawn events. Use `--include-withdrawn --on disclosed` when reviewing withdrawals. Ordinary `ca-history --db` continues to serve research observations.

The export writes a JSON snapshot to standard output. Each released row carries a source event ID, version, security, signed terms, publication and observation times, signoff and field evidence. The snapshot includes signed cancellations. Held rows are excluded from `events` and counted in `withheld_count`. The corresponding operational evidence and dispute history remain in the monitor store. To inspect the persistent conflict queue, run `python3 cli.py us-dividends --db runs/us-monitor/events.sqlite revision-conflicts`.

**Consumer contract.** Apply the complete, successfully decoded snapshot as a replacement for the selected source. Upserting only the listed event rows would leave previously released but newly held versions visible. Order snapshots by `evidence_cutoff` and keep older snapshots for audit. Do not replace a later current view with an earlier replay. A failed export or incomplete JSON must leave the previous snapshot intact.

All three commands describe the records available in the selected store. Empty event lists establish neither full disclosure coverage nor an absence of dividends. Official event releases do not issue a supplier claim verdict. The separate claim decision ledger and its consumer acknowledgments retain their existing behavior.
