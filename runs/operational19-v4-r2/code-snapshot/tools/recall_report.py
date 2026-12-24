"""Recall report: match ground-truth cash dividends against a discovery run.

For each ground-truth cash dividend, check whether the run produced a candidate
for that ticker whose field suggestions or competing table rows carry the same
amount + record date. Reports recall, per-ticker status and miss reasons.

Run from the repository root::

    python3 tools/recall_report.py --run runs/model-local/jglo-rules-recall \
        --start 2025-12-01 --end 2026-12-07
"""

import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from decimal import Decimal, InvalidOperation

from d2d.ground_truth_db import connect


def _amt(value):
    try:
        return Decimal(str(value)).normalize()
    except (InvalidOperation, ValueError, TypeError):
        return None


def _ticker(security_id):
    return security_id.split(":")[1]


def load_ground_truth(db, start, end):
    rows = db.execute(
        "SELECT e.security_id, v.dates, v.terms FROM events e "
        "JOIN event_versions v ON v.event_id=e.id "
        "WHERE v.version=(SELECT max(version) FROM event_versions w WHERE w.event_id=e.id) "
        "AND e.family='CASH_DIVIDEND'").fetchall()
    events = []
    for r in rows:
        dates, terms = json.loads(r["dates"]), json.loads(r["terms"])
        record = dates.get("record_date")
        declared = dates.get("declaration_date") or dates.get("announcement_date")
        amount = terms.get("amount_per_share")
        if not amount:
            continue
        # A dividend is in scope when its declaration or record date falls in the window.
        key_date = declared or record
        in_window = key_date and start <= date.fromisoformat(key_date) <= end
        events.append({"ticker": _ticker(r["security_id"]), "record_date": record,
                       "declared": declared, "amount": str(amount),
                       "in_window": in_window})
    return events


def load_candidates(run_dir):
    import sqlite3
    out = {}
    db_path = run_dir / "events.sqlite"
    if not db_path.is_file():
        return out
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    for row in conn.execute("SELECT ticker, metadata FROM discovery_candidate"):
        out.setdefault(row["ticker"], []).append(json.loads(row["metadata"]))
    conn.close()
    return out


def _matches(candidate, amount, record):
    for s in candidate.get("field_suggestions", []):
        vals = {f["field"]: f["value"] for f in candidate["field_suggestions"]}
        if _amt(vals.get("distribution_amount")) == _amt(amount) and vals.get("record_date") == record:
            return "field"
    for c in candidate.get("competing_components", []):
        if _amt(c.get("amount")) == _amt(amount) and c.get("dates", {}).get("record_date") == record:
            return "table"
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--start", type=date.fromisoformat, default=date(2025, 12, 1))
    parser.add_argument("--end", type=date.fromisoformat, default=date(2026, 12, 7))
    parser.add_argument("--db", type=Path, default=ROOT / "data/ground-truth.sqlite")
    args = parser.parse_args()

    db = connect(args.db)
    events = load_ground_truth(db, args.start, args.end)
    db.close()
    candidates = load_candidates(args.run)

    in_scope = [e for e in events if e["in_window"]]
    found, matched = [], []
    for e in in_scope:
        ticker_cands = candidates.get(e["ticker"], [])
        where = next((_matches(c, e["amount"], e["record_date"]) for c in ticker_cands
                      if _matches(c, e["amount"], e["record_date"])), None)
        if where:
            found.append({**e, "where": where})
        else:
            matched.append({**e, "candidates": len(ticker_cands)})

    total = len(in_scope)
    recall = len(found) / total if total else None
    print(f"cash dividends in window [{args.start} .. {args.end}]: {total}")
    print(f"found: {len(found)}  missed: {len(matched)}  recall: {recall:.1%}" if recall is not None else "recall: n/a")
    print()
    if matched:
        print("missed:")
        for e in sorted(matched, key=lambda x: x["ticker"]):
            cand = "candidate-but-no-match" if e["candidates"] else "no-candidate"
            print(f"  {e['ticker']:5} {e['record_date']}  ${e['amount']:>6}  {cand}")
    print()
    by_ticker = {}
    for e in in_scope:
        by_ticker.setdefault(e["ticker"], []).append(e)
    print(f"tickers with in-window dividends: {len(by_ticker)}  |  tickers with a found dividend: "
          f"{len({e['ticker'] for e in found})}")


if __name__ == "__main__":
    main()
