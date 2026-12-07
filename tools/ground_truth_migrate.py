"""Migrate data/ground-truth-46.json into the versioned SQLite store.

The store defaults to ``data/ground-truth.sqlite``. Import is idempotent: the
same event_id never creates a second row, so re-running is safe.

Run from the repository root::

    python3 tools/ground_truth_migrate.py [--db data/ground-truth.sqlite]
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from d2d.ground_truth_db import connect, counts, import_from_file

GT = ROOT / "data/ground-truth-46.json"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=ROOT / "data/ground-truth.sqlite")
    args = parser.parse_args()

    db = connect(args.db)
    try:
        added = import_from_file(db, GT)
    finally:
        db.close()

    db = connect(args.db)
    try:
        c = counts(db)
    finally:
        db.close()

    print(f"imported {added} new events from {GT}")
    print(f"store: {args.db}")
    for table, n in c.items():
        print(f"  {table:22s} {n}")


if __name__ == "__main__":
    main()
