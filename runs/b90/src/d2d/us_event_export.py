"""Export a read-only snapshot of the official US dividend versions available for release."""

import json
from pathlib import Path

from .official_release import load_release


def build_export(database, source, *, as_of=None):
    if not isinstance(source, str) or not source.strip():
        raise ValueError("supply a registered official source ID")
    release = load_release(database, source=source, as_of=as_of, heads_only=True)
    events = []
    for row in release["heads"]:
        if not row["eligible"]:
            continue
        events.append({
            **row["terms"],
            **{k: row[k] for k in (
                "source_id", "source_event_id", "security_id", "ticker", "version",
                "source_url", "document_sha256", "published_at", "observed_at",
                "reviewer", "signed_at", "evidence",
            )},
        })
    events.sort(key=lambda row: (row["security_id"], row["source_event_id"]))
    return {
        "format": "us-official-dividend-snapshot-1",
        "snapshot_mode": "replace_source",
        "official_source": source,
        "evidence_cutoff": release["cutoff"],
        "coverage": "not_established",
        "released_count": len(events),
        "withheld_count": len(release["heads"]) - len(events),
        "events": events,
    }


def bind_cli(parser):
    location = parser.add_mutually_exclusive_group(required=True)
    location.add_argument("--database", type=Path, help="Monitor's events.sqlite")
    location.add_argument("--monitor-root", type=Path, help="US monitor output directory")
    parser.add_argument("--source", required=True, help="Registered official source ID")
    parser.add_argument("--as-of", help="Timezone-aware cutoff for a point-in-time export")
    parser.set_defaults(fn=export_command)


def export_command(args):
    database = args.database if args.database is not None else args.monitor_root / "events.sqlite"
    snapshot = build_export(database, args.source, as_of=args.as_of)
    print(json.dumps(snapshot, ensure_ascii=False, indent=2))
