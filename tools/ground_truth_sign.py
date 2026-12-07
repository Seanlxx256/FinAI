"""Sign a ground-truth event with a bound original hash and field citations.

A signoff is valid only when it binds the event's current version, a real
64-hex original hash, an authorized reviewer (from a roster) and field-level
citations. Changing the event's terms later makes the signoff ``stale``.

Run from the repository root::

    python3 tools/ground_truth_sign.py --event aapl-div-2026-11-12 \\
        --reviewer alice --sha256 <64-hex> --note "confirmed against Apple 8-K" \\
        [--roster data/reviewers.json] [--citation field=quote]
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from d2d.ground_truth_db import connect, sign_event

DB = ROOT / "data/ground-truth.sqlite"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DB)
    parser.add_argument("--event", required=True)
    parser.add_argument("--reviewer", required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--note", default="")
    parser.add_argument("--roster", type=Path)
    parser.add_argument("--citation", action="append", default=[],
                        help="field=quote; repeat for each field citation")
    args = parser.parse_args()

    citations = []
    for item in args.citation:
        if "=" not in item:
            parser.error("--citation must look like field=quote")
        field, quote = item.split("=", 1)
        citations.append({"field": field, "quote": quote})

    db = connect(args.db)
    try:
        review_id = sign_event(db, args.event, args.reviewer, args.sha256,
                               citations=citations, note=args.note,
                               roster_path=args.roster)
    finally:
        db.close()
    print(f"signed {args.event} (review {review_id})")


if __name__ == "__main__":
    main()
