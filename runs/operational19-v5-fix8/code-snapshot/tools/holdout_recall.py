"""Verify the rules generalise: recall on calibration vs holdout tickers.

A deterministic hash splits tickers into a calibration set (the cases the rules
were written against) and a holdout set (never seen). If holdout recall is close
to calibration recall the rules generalise; if holdout collapses, the rules have
memorised the answers instead of the SEC phrasing.

Run from the repository root::

    python3 tools/holdout_recall.py --run runs/model-local/jglo-rules-recall-v3
"""

import argparse
import hashlib
import json
import sqlite3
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


def split_tickers(tickers, bucket=3, salt="us-dividend-holdout-v1"):
    cal, hold = [], []
    for t in sorted(tickers):
        h = int(hashlib.sha256(f"{salt}:{t}".encode()).hexdigest(), 16)
        (hold if h % bucket == 0 else cal).append(t)
    return cal, hold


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
        amount = terms.get("amount_per_share")
        record = dates.get("record_date")
        declared = dates.get("declaration_date") or dates.get("announcement_date")
        key = declared or record
        if not amount or not key:
            continue
        in_window = date.fromisoformat(key) <= end and date.fromisoformat(key) >= start
        events.append({"ticker": ticker, "amount": str(amount), "record": record, "in_window": in_window})
    db.close()
    return events


def load_candidates(run_dir):
    db = run_dir / "events.sqlite"
    if not db.is_file():
        return {}
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    out = {}
    for row in conn.execute("SELECT ticker, metadata FROM discovery_candidate"):
        m = json.loads(row["metadata"])
        amounts = {s["value"] for s in m.get("field_suggestions", []) if s["field"] == "distribution_amount"}
        records = {s["value"] for s in m.get("field_suggestions", []) if s["field"] == "record_date"}
        for c in m.get("competing_components", []):
            if c.get("amount"):
                amounts.add(c["amount"])
            if (c.get("dates") or {}).get("record_date"):
                records.add(c["dates"]["record_date"])
        out.setdefault(row["ticker"], []).append((amounts, records))
    conn.close()
    return out


def recall(events, tickers, candidates):
    ticker_set = set(tickers)
    in_scope = [e for e in events if e["in_window"] and e["ticker"] in ticker_set]
    found = 0
    for e in in_scope:
        hits = candidates.get(e["ticker"], [])
        if any(_amt(e["amount"]) in {_amt(a) for a in amts} and e["record"] in recs for amts, recs in hits):
            found += 1
    return found, len(in_scope)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--db", type=Path, default=ROOT / "data/ground-truth.sqlite")
    parser.add_argument("--start", type=date.fromisoformat, default=date(2025, 12, 1))
    parser.add_argument("--end", type=date.fromisoformat, default=date(2026, 12, 7))
    args = parser.parse_args()

    events = load_events(args.db, args.start, args.end)
    tickers = sorted({e["ticker"] for e in events})
    cal, hold = split_tickers(tickers)
    candidates = load_candidates(args.run)

    cal_hit, cal_total = recall(events, cal, candidates)
    hold_hit, hold_total = recall(events, hold, candidates)
    cal_pct = cal_hit / cal_total if cal_total else None
    hold_pct = hold_hit / hold_total if hold_total else None

    print(f"split: {len(cal)} calibration / {len(hold)} holdout tickers")
    print(f"calibration recall: {cal_hit}/{cal_total} = {cal_pct:.0%}" if cal_pct is not None else "calibration: n/a")
    print(f"holdout recall:     {hold_hit}/{hold_total} = {hold_pct:.0%}" if hold_pct is not None else "holdout: n/a")
    if cal_pct is not None and hold_pct is not None:
        gap = cal_pct - hold_pct
        verdict = ("overfit risk (holdout much worse)" if gap > 0.25 else
                   "generalising" if gap < 0.15 else "borderline")
        print(f"gap (calibration - holdout): {gap:.0%}  →  {verdict}")


if __name__ == "__main__":
    main()
