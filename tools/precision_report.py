"""Over-production report: how many candidates are right, repeated, or noise.

Run from the repository root::

    python3 tools/precision_report.py --run runs/model-local/jglo-rules-recall-v3
"""

import argparse
import json
import sqlite3
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from d2d.ground_truth_db import connect


def load_events(db_path, start, end):
    db = connect(db_path)
    events = []
    for r in db.execute(
            "SELECT e.security_id, v.dates, v.terms FROM events e "
            "JOIN event_versions v ON v.event_id=e.id "
            "WHERE v.version=(SELECT max(version) FROM event_versions w WHERE w.event_id=e.id) "
            "AND e.family='CASH_DIVIDEND'"):
        ticker = r["security_id"].split(":")[1]
        dates, terms = json.loads(r["dates"]), json.loads(r["terms"])
        amount, record = terms.get("amount_per_share"), dates.get("record_date")
        declared = dates.get("declaration_date") or dates.get("announcement_date")
        key = declared or record
        if not amount or not key:
            continue
        if start <= date.fromisoformat(key) <= end:
            events.append((ticker, str(amount), record))
    db.close()
    return events


def load_candidates(run_dir):
    db = run_dir / "events.sqlite"
    if not db.is_file():
        return []
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    out = []
    for row in conn.execute("SELECT ticker, metadata FROM discovery_candidate"):
        m = json.loads(row["metadata"])
        amounts = {s["value"] for s in m.get("field_suggestions", []) if s["field"] == "distribution_amount"}
        records = {s["value"] for s in m.get("field_suggestions", []) if s["field"] == "record_date"}
        for amt in amounts:
            for rec in records:
                out.append((row["ticker"], amt, rec))
    conn.close()
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--db", type=Path, default=ROOT / "data/ground-truth.sqlite")
    parser.add_argument("--start", type=date.fromisoformat, default=date(2025, 12, 1))
    parser.add_argument("--end", type=date.fromisoformat, default=date(2026, 12, 7))
    args = parser.parse_args()

    events = load_events(args.db, args.start, args.end)
    candidates = load_candidates(args.run)

    matched_keys = set()
    hit = dup = extra = 0
    for ticker, amt, rec in candidates:
        key = (ticker, amt, rec)
        if key in events:
            if key in matched_keys:
                dup += 1
            else:
                matched_keys.add(key)
                hit += 1
        else:
            extra += 1

    total = len(candidates)
    print(f"候选总数: {total}")
    print(f"真值事件(窗口内): {len(events)}")
    print(f"命中(去重): {hit}  →  recall {hit}/{len(events)} = {hit/len(events):.0%}" if events else "n/a")
    print(f"重复(同一事件多次): {dup}")
    print(f"多报(对不上真值): {extra}")
    print(f"精确率(去重命中/总候选): {hit}/{total} = {hit/total:.0%}" if total else "n/a")


if __name__ == "__main__":
    main()
