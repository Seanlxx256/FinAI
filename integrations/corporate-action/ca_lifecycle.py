"""Build the scheduled-event watchlist and business-date report from dated evidence."""

import argparse
import json
import sqlite3
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

from ca_overview import DATE_ROLES, SNAPSHOT, date_map, http_url, iso_day, read_json
from stage3_collect import put_json


OUTPUT = "ca_lifecycle.json"
NYSE_CALENDAR = "https://www.nyse.com/trade/hours-calendars"
CLOSURES = {
    2026: "01-01 01-19 02-16 04-03 05-25 06-19 07-03 09-07 11-26 12-25",
    2027: "01-01 01-18 02-15 03-26 05-31 06-18 07-05 09-06 11-25 12-24",
    2028: "01-17 02-21 04-14 05-29 06-19 07-04 09-04 11-23 12-25",
}
ROLES = {
    "CASH_DIVIDEND": ("ex_date", "pay_date"),
    "STOCK_SPLIT": ("market_effective_date", "scheduled_trade_date"),
    "REVERSE_STOCK_SPLIT": ("market_effective_date", "scheduled_trade_date"),
    "SPIN_OFF": ("market_effective_date", "completion_date", "distribution_date"),
    "CASH_MERGER": ("completion_date",),
}
CONTRACTS = {
    "CASH_DIVIDEND": ("announcement_date", "ex_date", "record_date", "pay_date", "amount_per_share", "currency"),
    "STOCK_SPLIT": ("market_date", "split_ratio", "share_class"),
    "REVERSE_STOCK_SPLIT": ("market_date", "split_ratio", "share_class"),
    "SPIN_OFF": ("market_date", "parent_ticker", "child_ticker", "child_per_parent", "record_date"),
    "CASH_MERGER": ("completion_date", "target", "cash_per_share"),
}


def verification_task(event, base):
    fields = {**base["dates"], **base["terms"]}
    roles = business_roles(event["family"], base["dates"])
    aliases = {"market_date": fields.get(roles[0]),
               "split_ratio": fields.get("split_ratio") or fields.get("new_per_old"),
               "target": fields.get("target") or fields.get("target_ticker")}
    missing = [name for name in CONTRACTS[event["family"]]
               if fields.get(name, aliases.get(name)) in (None, "")]
    # Preserve the original contract result until an amendment changes its terms.
    status = event["status"]
    if status == "VERIFIED" and not any(v["action"] == "AMEND" for v in base["versions"]):
        return {**base, "verification_status": "VERIFIED", "verification_gaps": []}
    if status == "BLOCKED" and not any(v["action"] == "AMEND" for v in base["versions"]):
        return {**base, "verification_status": "BLOCKED",
                "verification_gaps": sorted(set(missing) | set(event.get("missing", [])))}
    return {**base, "verification_status": "AWAITING_VERIFICATION",
            "verification_gaps": missing or ["FIELD_EVIDENCE_REVIEW"]}


def prior_session(day):
    day -= timedelta(days=1)
    while True:
        if day.year not in CLOSURES:
            raise ValueError("NYSE calendar year is unavailable. Supply the market date with --day.")
        if day.weekday() < 5 and day.isoformat()[5:] not in CLOSURES[day.year].split():
            return day
        day -= timedelta(days=1)


def revision_records(path, cutoff):
    records = {}
    for source in sorted(Path(path).glob("*.json")):
        for row in read_json(source):
            public = iso_day(row.get("public_date"))
            if (not public or row.get("action") not in {"AMEND", "CANCEL", "CONFIRM"}
                    or not http_url(row.get("source_url")) or not row.get("locator")
                    or not row.get("evidence_text")):
                raise ValueError(f"Invalid CA revision evidence in {source}")
            if public <= cutoff:
                key = (row["event_id"], public, row["sequence"])
                if key in records and row != records[key]:
                    raise ValueError(f"Conflicting CA revision sequence: {key}")
                records[key] = row
    return [records[key] for key in sorted(records)]


def event_versions(event, records):
    dates = date_map(event)
    terms = dict(event["terms"])
    versions = []
    confirmed = {}
    cancelled = False
    for record in records:
        action = record["action"]
        if action == "AMEND":
            changes = record.get("dates", {})
            if any(role not in DATE_ROLES or (new is not None and not iso_day(new))
                   for role, new in changes.items()):
                raise ValueError(f"Invalid dates for CA revision {event['id']}")
            term_changes = record.get("terms", {})
            before = {"dates": {r: dates.get(r) for r in changes},
                      "terms": {key: terms.get(key) for key in term_changes}}
            versions.append({**record, "before": before})
            for role, new in changes.items():
                if dates.get(role) != new:
                    confirmed.pop(role, None)
                if new is None:
                    dates.pop(role, None)
                else:
                    dates[role] = new
            terms.update(term_changes)
        elif action == "CANCEL":
            cancelled = True
            versions.append(record)
        elif record.get("role") in ROLES[event["family"]] and (
                iso_day(record.get("date")) and dates.get(record["role"]) == record["date"]
                and record["date"] <= record["public_date"]):
            confirmed[record["role"]] = record["date"]
            versions.append(record)
        else:
            raise ValueError(f"CA confirmation must identify a matching, elapsed business date: {event['id']}")
    return dates, terms, versions, confirmed, cancelled


def business_roles(family, dates):
    roles = ROLES[family]
    if family == "CASH_DIVIDEND":
        return roles
    # Choose one market/business date. Issuer legal and market dates may differ.
    return (next((role for role in roles if role in dates), roles[0]),)


def build_lifecycle(activity, matrix, manifest, revisions=()):
    target = manifest["check_date"]
    window_start = manifest["search_window"][0]
    cutoff = manifest.get("disclosure_through", target)
    cells = {(row["ticker"], row["family"]): row for row in matrix}
    by_id = defaultdict(list)
    for revision in revisions:
        by_id[revision["event_id"]].append(revision)
    report, watchlist, changes, unresolved, verification = [], [], [], [], []
    applied = set()
    for event in activity["catalog"]:
        ticker, family = event["ticker"], event["family"]
        if family not in ROLES:
            continue
        cell = cells.get((ticker, family), {})
        identities = {event["id"], event.get("library_id")} - {None}
        records = sorted((r for identity in identities for r in by_id.get(identity, [])),
                         key=lambda r: (r["public_date"], r["sequence"]))
        if event["status"] == "LEAD_REVIEW":
            records = []
        applied.update(r["event_id"] for r in records)
        dates, terms, versions, confirmed, cancelled = event_versions(event, records)
        base = {"event_id": event["id"], "ticker": ticker, "family": family, "terms": terms,
                "dates": dates, "sources": event["sources"], "versions": versions,
                "evidence_status": event["status"], "cell_id": cell.get("cell_id"),
                "search_state": cell.get("state", "NOT_COMPLETED")}
        for change in versions:
            moved_from_target = target in change.get("before", {}).get("dates", {}).values()
            cancelled_target = change["action"] == "CANCEL" and target in dates.values()
            if change["public_date"] >= window_start or moved_from_target or cancelled_target:
                changes.append({**base, "change": change})
        if cancelled:
            continue
        task = verification_task(event, base)
        verification.append(task)
        base.update(verification_status=task["verification_status"], verification_gaps=task["verification_gaps"])
        roles = business_roles(family, dates)
        if event["status"] == "LEAD_REVIEW":
            if event.get("check_date") == target or any(window_start <= d <= cutoff for d in dates.values()):
                unresolved.append({**base, "reason": "EVENT_LEAD"})
            elif cell.get("has_lineage_lead") and event.get("check_date") == cell.get("check_date"):
                unresolved.append({**base, "reason": "EVENT_LEAD"})
            continue
        for role in roles:
            due = dates.get(role)
            if due == target:
                state = "EXECUTION_CONFIRMED" if confirmed.get(role) == due else "OFFICIAL_DATE"
                report.append({**base, "role": role, "date": due, "state": state})
            elif due and due > target:
                watchlist.append({**base, "role": role, "date": due, "state": "SCHEDULED"})
            elif not due and (not dates or max(dates.values()) >= window_start):
                unresolved.append({**base, "role": role, "reason": "MISSING_BUSINESS_DATE"})
    key = lambda row: (row.get("date", ""), row["ticker"], row["family"], row.get("role", ""), row["event_id"])
    search_states = Counter(row["state"] for row in matrix)
    return {
        "run_id": manifest["run_id"], "target": target, "disclosure_through": cutoff,
        "time_zone": "America/New_York", "run_finished_at": manifest.get("finished_at"),
        "search_window": manifest["search_window"], "coverage": {
            "companies": len(activity["companies"]), "cells": len(matrix), "states": dict(search_states),
        },
        "events": sorted(report, key=key), "watchlist": sorted(watchlist, key=key),
        "changes": changes, "unresolved": sorted(unresolved, key=key),
        "unlinked_revisions": sorted(set(by_id) - applied),
        "verification_counts": dict(Counter(row["verification_status"] for row in verification)),
        "verification_queue": sorted((row for row in verification if row["verification_status"] != "VERIFIED"),
                                     key=lambda row: (row["ticker"], row["family"], row["event_id"])),
    }


def write_report(run_dir, root):
    manifest = read_json(run_dir / "run_manifest.json")
    matrix = read_json(run_dir / "matrix.json")["cells"]
    activity = read_json(run_dir / SNAPSHOT)
    cutoff = manifest.get("disclosure_through", manifest["check_date"])
    report = build_lifecycle(activity, matrix, manifest, revision_records(root / "data/ca-revisions", cutoff))
    put_json(run_dir / OUTPUT, report)
    return report


def persist_activity(database, activity, report):
    with sqlite3.connect(database) as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS ca_activity_snapshots (
            run_id TEXT PRIMARY KEY, target_date TEXT NOT NULL, payload TEXT NOT NULL
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS ca_activity_events (
            run_id TEXT NOT NULL, event_id TEXT NOT NULL, ticker TEXT NOT NULL, event_type TEXT NOT NULL,
            payload TEXT NOT NULL, PRIMARY KEY (run_id, event_id)
        )""")
        conn.execute("INSERT OR REPLACE INTO ca_activity_snapshots VALUES (?, ?, ?)",
                     (activity["run_id"], activity["as_of"], json.dumps(report, ensure_ascii=False)))
        conn.execute("DELETE FROM ca_activity_events WHERE run_id=?", (activity["run_id"],))
        conn.executemany("INSERT INTO ca_activity_events VALUES (?, ?, ?, ?, ?)",
                         ((activity["run_id"], row["id"], row["ticker"], row["family"],
                           json.dumps(row, ensure_ascii=False)) for row in activity["catalog"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path)
    args = parser.parse_args()
    report = write_report(args.run_dir, Path(__file__).resolve().parent)
    print(f"{report['target']}: {len(report['events'])} due, {len(report['watchlist'])} scheduled, "
          f"{len(report['unresolved'])} evidence gaps")
