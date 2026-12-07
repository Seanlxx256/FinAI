"""Build a business-date dividend report from a versioned US monitor store."""

import argparse
from contextlib import closing
from datetime import date, datetime
import json
from pathlib import Path
import sqlite3
from zoneinfo import ZoneInfo

from d2d.us_store import _current, _now, _timestamp


BUSINESS_DATES = ("ex_date", "pay_date")
MARKET_ZONE = ZoneInfo("America/New_York")
DISPLAY_FIELDS = ("source_event_id", "security_id", "version", "published_at",
                  "observed_at", "amount", "currency", "component", "amount_basis",
                  "record_date", "ex_date", "pay_date", "document_sha256")


def build_report(database, official_source, target, *, as_of=None):
    """Use the latest evidence both published and observed by the supplied cutoff."""
    day = target.isoformat()
    cutoff = _timestamp(as_of) if as_of else _now()
    uri = Path(database).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        source = db.execute("SELECT role FROM source WHERE id=?", (official_source,)).fetchone()
        if source is None or source["role"] != "official":
            raise ValueError(f"expected a registered official source: {official_source}")
        events = _current(db, official_source, cutoff)
        evidence = db.execute("""
            SELECT v.event_id, v.version, v.payload, v.published_at, v.observed_at, doc.url, doc.sha256
            FROM event_version v JOIN event e ON e.id=v.event_id
            LEFT JOIN document_version doc ON doc.id=v.document_id
            WHERE e.source_id=? AND v.observed_at<=? AND v.published_at<=?
        """, (official_source, cutoff, cutoff))
        versions = {(row["event_id"], row["version"]): row for row in evidence}
        conflicts = db.execute("""
            SELECT r.id, r.event_id, r.current_version, r.reason, r.payload, d.url
            FROM revision_conflict r JOIN event e ON e.id=r.event_id
            LEFT JOIN document_version d ON d.id=r.document_id
            WHERE e.source_id=? AND r.observed_at<=? AND r.published_at<=?
            ORDER BY r.id
        """, (official_source, cutoff, cutoff))
        disputes = {}
        for row in conflicts:
            disputes.setdefault((row["event_id"], row["current_version"]), []).append({
                "reason": row["reason"], "terms": json.loads(row["payload"]), "source_url": row["url"],
            })

    announced, due, watchlist, changes, review = [], [], [], [], []
    for event in events:
        identity = event["id"], event["version"]
        item = {field: event[field] for field in DISPLAY_FIELDS if field in event}
        item["source_url"] = versions[identity]["url"]
        previous = versions.get((event["id"], event["version"] - 1))
        before = json.loads(previous["payload"]) if previous else {}
        dates_changed = any(event.get(role) != before.get(role) for role in BUSINESS_DATES)
        target_affected = any(day in (before.get(role), event.get(role)) for role in BUSINESS_DATES)
        disputed = disputes.get(identity)
        first = versions.get((event["id"], 1))
        if first and datetime.fromisoformat(first["published_at"]).astimezone(MARKET_ZONE).date() == target:
            first_terms = json.loads(first["payload"])
            if first_terms["state"] == "announced":
                announced.append({
                    **{key: first_terms[key] for key in DISPLAY_FIELDS if key in first_terms},
                    "source_event_id": event["source_event_id"], "security_id": event["security_id"],
                    "version": 1, "source_url": first["url"], "document_sha256": first["sha256"],
                    "published_at": first["published_at"], "observed_at": first["observed_at"],
                    "current_version": event["version"], "current_state": event["state"],
                    "under_review": bool(disputed),
                })
        if disputed:
            review.append({**item, "reason": "revision_conflict", "conflicts": disputed})
            continue
        if event["state"] == "cancelled":
            if target_affected:
                changes.append({**item, "change": "cancelled", "before": before,
                                "previous_source_url": previous["url"] if previous else None})
            continue
        if previous and dates_changed and target_affected:
            changes.append({**item, "change": "date_amended", "before": before,
                            "previous_source_url": previous["url"]})
        missing = [role for role in BUSINESS_DATES if not event.get(role)]
        if missing:
            review.append({**item, "reason": "missing_business_dates", "fields": missing})
        for role in BUSINESS_DATES:
            value = event.get(role)
            if value and value >= day:
                row = {**item, "business_date": value, "date_role": role,
                       "status": "official_date" if value == day else "scheduled"}
                (due if value == day else watchlist).append(row)

    def order(row):
        return row["business_date"], row["security_id"], row["source_event_id"], row["date_role"]

    return {
        "target_date": day, "evidence_cutoff": cutoff, "official_source": official_source,
        "market_timezone": MARKET_ZONE.key, "coverage": "not_established",
        "event_type": "US-DIST", "official_events_examined": len(events),
        "announced": sorted(announced,key=lambda row:(row["published_at"],row["security_id"],row["source_event_id"])),
        "due": sorted(due, key=order), "watchlist": sorted(watchlist, key=order),
        "changes": changes, "review": review,
    }


def bind_cli(parser):
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--database", type=Path, help="Monitor's events.sqlite")
    inputs.add_argument("--monitor-root",type=Path,help="US monitor output directory")
    parser.add_argument("--source", required=True, help="Registered official source ID")
    parser.add_argument("--day", type=date.fromisoformat, required=True, help="Target US market date")
    parser.add_argument("--as-of", help="Timezone-aware evidence cutoff for historical replay")
    parser.set_defaults(fn=report_command)


def report_command(args):
    database = args.database if args.database is not None else args.monitor_root/"events.sqlite"
    print(json.dumps(build_report(database, args.source, args.day, as_of=args.as_of),
                     ensure_ascii=True, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    bind_cli(parser)
    report_command(parser.parse_args())


if __name__ == "__main__":
    main()
