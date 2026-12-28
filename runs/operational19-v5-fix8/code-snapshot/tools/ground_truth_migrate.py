"""Migrate data/ground-truth-46.json into the versioned SQLite store.

The store defaults to ``data/ground-truth.sqlite``. Import is idempotent: the
same event_id never creates a second row. Changed unsigned candidates get a new
version. Supplier claims are also bound to
ground-truth events so the expected verdict is answerable per claim.

Run from the repository root::

    python3 tools/ground_truth_migrate.py [--db data/ground-truth.sqlite]
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from d2d.ground_truth_db import bind_claim, connect, counts, import_from_file, refresh_unsigned_candidates
from d2d.research_resolution import term_equal

GT = ROOT / "data/ground-truth-46.json"

_VERDICT = {"VERIFIED": "VERIFIED", "INDICATIVE": "INDICATIVE", "BLOCKED": "BLOCKED",
            "PENDING_EVIDENCE": "PENDING_EVIDENCE", "REVIEW_REQUIRED": "REVIEW_REQUIRED"}


def bind_supplier_claims(db, gt):
    """Bind each supplier claim to its ground-truth event (by record date)."""
    events = gt["events"]
    by_ticker = {}
    for event in events:
        by_ticker.setdefault(event["ticker"], []).append(event)
    bound = 0
    for ticker, claim in (gt.get("supplier_claims") or {}).items():
        source = claim.get("source")
        sid = claim.get("source_event_id")
        verdict = claim.get("verdict")
        if not source or not sid or not verdict:
            continue
        fields = claim.get("fields", {})
        event_id, diffs = None, {}
        record = fields.get("record_date")
        matches = [event for event in by_ticker.get(ticker, []) if record and event["family"] == "CASH_DIVIDEND"
                   and event.get("dates", {}).get("record_date") == record]
        if len(matches) > 1:
            # A shared record date cannot identify an installment. Require
            # corroborating payment and rate terms before binding a claim.
            matches = [event for event in matches if fields.get("pay_date") and fields.get("distribution_amount")
                       and event["dates"].get("payment_date") == fields["pay_date"]
                       and term_equal("amount", event.get("terms", {}).get("amount_per_share"),
                                      fields["distribution_amount"])]
        if len(matches) == 1:
            event = matches[0]
            event_id = event["event_id"]
            amt = event.get("terms", {}).get("amount_per_share")
            if amt is not None and not term_equal("amount", amt, fields.get("distribution_amount")):
                diffs["amount"] = {"claim": fields.get("distribution_amount"), "event": amt}
            pay = event.get("dates", {}).get("payment_date")
            if pay != fields.get("pay_date"):
                diffs["pay_date"] = {"claim": fields.get("pay_date"), "event": pay}
        expected = _VERDICT.get(verdict, "PENDING_EVIDENCE")  # "无派息 claim" -> pending
        bind_claim(db, source, sid, 1, expected, event_id=event_id, field_differences=diffs)
        bound += 1
    return bound


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=ROOT / "data/ground-truth.sqlite")
    args = parser.parse_args()

    import json
    gt = json.loads(GT.read_text(encoding="utf-8"))

    db = connect(args.db)
    try:
        added = import_from_file(db, GT)
        refreshed = refresh_unsigned_candidates(db, gt["events"])
        bound = bind_supplier_claims(db, gt)
    finally:
        db.close()

    db = connect(args.db)
    try:
        c = counts(db)
    finally:
        db.close()

    print(f"imported {added} new events; refreshed {refreshed} candidates; bound {bound} supplier claims")
    print(f"store: {args.db}")
    for table, n in c.items():
        print(f"  {table:22s} {n}")


if __name__ == "__main__":
    main()
