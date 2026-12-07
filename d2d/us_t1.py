"""Build a business-date dividend report from a versioned US monitor store."""

import argparse
from datetime import date, datetime
import json
from pathlib import Path
from zoneinfo import ZoneInfo

from d2d.contract import prev_business_day
from d2d.official_release import load_release


BUSINESS_DATES = ("ex_date", "pay_date")
MARKET_ZONE = ZoneInfo("America/New_York")
DISPLAY_FIELDS = ("source_event_id", "security_id", "version", "published_at",
                  "observed_at", "amount", "currency", "component", "amount_basis",
                  "record_date", "ex_date", "pay_date", "document_sha256")


def default_target_day(today=None):
    """The previous completed NYSE session for the given NY date (today by default)."""
    today = today or datetime.now(MARKET_ZONE).date()
    return prev_business_day(today)


def _item(row):
    terms = {**row["terms"], **row}
    return {**{field: terms[field] for field in DISPLAY_FIELDS if field in terms},
            "source_id": row["source_id"], "source_url": row["source_url"],
            "release_eligible": row["eligible"], "signed_at": row["signed_at"]}


def build_report(database, official_source, target, *, as_of=None, operational=False):
    """Build a formal report by default. The operational view can show unsigned schedules."""
    if not official_source:
        raise ValueError("expected a registered official source")
    day = target.isoformat()
    result = load_release(database, source=official_source, as_of=as_of)
    versions = result["versions"]
    announced, due, watchlist, changes, review = [], [], [], [], []

    def visible(row):
        if not row or row["conflicts"]:
            return False
        if row["eligible"]:
            return True
        # An unsigned schedule is useful for triage. A damaged or contradicted record is not a schedule.
        return (operational and row["terms"].get("state") in {"announced", "cancelled"}
                and all(r in {"missing_original", "missing_signoff", "original_retention_expired"} for r in row["reasons"]))

    for row in result["heads"]:
        event_id, version = row["id"], row["version"]
        event, item = row["terms"], _item(row)
        if not row["eligible"]:
            reasons = row["reasons"]
            review.append({
                **{k: row[k] for k in ("source_id", "source_event_id", "security_id", "version")},
                "reason": "revision_conflict" if row["conflicts"] else reasons[0], "reasons": reasons,
                "action": "human_review" if row["conflicts"] else "obtain_evidence_or_signoff",
                "conflict_ids": [c["id"] for c in row["conflicts"]],
            })
        if not visible(row):
            continue
        first = versions.get((event_id, 1))
        if (visible(first) and first["terms"]["state"] == "announced" and
                datetime.fromisoformat(first["published_at"]).astimezone(MARKET_ZONE).date() == target):
            announced.append({**_item(first), "current_version": version,
                              "current_state": event["state"]})
        previous = versions.get((event_id, version - 1))
        before = previous["terms"] if visible(previous) else {}
        target_affected = any(day in (before.get(role), event.get(role)) for role in BUSINESS_DATES)
        if event["state"] == "cancelled":
            if target_affected:
                changes.append({**item, "change": "cancelled", "before": before,
                                "previous_source_url": previous["source_url"] if before else None})
            continue
        if before and target_affected and any(event.get(k) != before.get(k) for k in BUSINESS_DATES):
            changes.append({**item, "change": "date_amended", "before": before,
                            "previous_source_url": previous["source_url"]})
        missing = [role for role in BUSINESS_DATES if not event.get(role)]
        if missing:
            review.append({**item, "reason": "missing_business_dates", "fields": missing})
        for role in BUSINESS_DATES:
            value = event.get(role)
            if value and value >= day:
                status = ("official_date" if row["eligible"] else "source_reported_date") if value == day else "scheduled"
                entry = {**item, "business_date": value, "date_role": role, "status": status}
                (due if value == day else watchlist).append(entry)

    def order(row):
        return row["business_date"], row["security_id"], row["source_event_id"], row["date_role"]

    return {
        "target_date": day, "evidence_cutoff": result["cutoff"], "official_source": official_source,
        "market_timezone": MARKET_ZONE.key, "coverage": "not_established",
        "event_type": "US-DIST", "official_events_examined": len(result["heads"]),
        "view": "operational" if operational else "formal",
        "announced": sorted(announced,key=lambda row:(row["published_at"],row["security_id"],row["source_event_id"])),
        "due": sorted(due, key=order), "watchlist": sorted(watchlist, key=order),
        "changes": changes, "review": review,
    }


def bind_cli(parser):
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--database", type=Path, help="Monitor's events.sqlite")
    inputs.add_argument("--monitor-root",type=Path,help="US monitor output directory")
    parser.add_argument("--source", required=True, help="Registered official source ID")
    parser.add_argument("--day", type=date.fromisoformat, help="Target US market date; defaults to the previous completed NYSE session")
    parser.add_argument("--as-of", help="Timezone-aware evidence cutoff for historical replay")
    parser.add_argument("--operational", action="store_true", help="Include unsigned source schedules for investigation only")
    parser.set_defaults(fn=report_command)


def report_command(args):
    database = args.database if args.database is not None else args.monitor_root/"events.sqlite"
    target = args.day if args.day is not None else default_target_day()
    print(json.dumps(build_report(database, args.source, target, as_of=args.as_of, operational=args.operational),
                     ensure_ascii=True, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    bind_cli(parser)
    report_command(parser.parse_args())


if __name__ == "__main__":
    main()
