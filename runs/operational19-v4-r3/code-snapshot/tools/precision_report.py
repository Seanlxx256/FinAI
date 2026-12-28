"""Over-production report: how many candidates are right, repeated, or noise.

Amounts are compared numerically so "1" and "1.00" count as the same dividend.

    python3 tools/precision_report.py --run runs/model-local/jglo-rules-recall-v5
"""

import argparse
import json
import sqlite3
import sys
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from d2d.ground_truth_db import connect


def _amt(value):
    try:
        return Decimal(str(value)).normalize()
    except (InvalidOperation, ValueError, TypeError):
        return None


def _key(ticker, amount, record):
    return (ticker, _amt(amount), record)


def load_events(db_path, start, end):
    db = connect(db_path)
    events = set()
    for r in db.execute(
            "SELECT e.security_id, v.dates, v.terms FROM events e "
            "JOIN event_versions v ON v.event_id=e.id "
            "WHERE v.version=(SELECT max(version) FROM event_versions w WHERE w.event_id=e.id) "
            "AND e.family='CASH_DIVIDEND'"):
        ticker = r["security_id"].split(":")[1]
        dates, terms = json.loads(r["dates"]), json.loads(r["terms"])
        amount, record = terms.get("amount_per_share"), dates.get("record_date")
        declared = dates.get("declaration_date") or dates.get("announcement_date")
        key_date = declared or record
        if not amount or not key_date:
            continue
        if start <= date.fromisoformat(key_date) <= end:
            events.add(_key(ticker, amount, record))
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
        for s in m.get("field_suggestions", []):
            if s["field"] == "distribution_amount":
                for r in m.get("field_suggestions", []):
                    if r["field"] == "record_date":
                        out.append(_key(row["ticker"], s["value"], r["value"]))
        for c in m.get("competing_components", []):
            if c.get("amount") and (c.get("dates") or {}).get("record_date"):
                out.append(_key(row["ticker"], c["amount"], c["dates"]["record_date"]))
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
    for key in candidates:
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
