"""Build a business-date dividend report from a versioned US monitor store."""

import argparse
from contextlib import closing
from datetime import date
import json
from pathlib import Path
import sqlite3

from d2d.us_store import _current, _now, _timestamp


BUSINESS_DATES = ("ex_date", "pay_date")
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
            SELECT v.event_id, v.version, v.payload, doc.url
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

    due, watchlist, changes, review = [], [], [], []
    for event in events:
        identity = event["id"], event["version"]
        item = {field: event[field] for field in DISPLAY_FIELDS if field in event}
        item["source_url"] = versions[identity]["url"]
        previous = versions.get((event["id"], event["version"] - 1))
        before = json.loads(previous["payload"]) if previous else {}
        dates_changed = any(event.get(role) != before.get(role) for role in BUSINESS_DATES)
        target_affected = any(day in (before.get(role), event.get(role)) for role in BUSINESS_DATES)
        disputed = disputes.get(identity)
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
        "event_type": "US-DIST", "official_events_examined": len(events),
        "due": sorted(due, key=order), "watchlist": sorted(watchlist, key=order),
        "changes": changes, "review": review,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True, help="Monitor's events.sqlite")
    parser.add_argument("--source", required=True, help="Registered official source ID")
    parser.add_argument("--day", type=date.fromisoformat, required=True, help="Target US market date")
    parser.add_argument("--as-of", help="Timezone-aware evidence cutoff for historical replay")
    args = parser.parse_args()
    print(json.dumps(build_report(args.database, args.source, args.day, as_of=args.as_of),
                     ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
