"""Pre-warm the archive index cache for the dividend tasks.

The Wayback availability/index API is rate-limited per IP and refused mid-run,
so the index is queried once, offline, and stored in data/wayback-cdx.json.
The discovery code reads that file at run time.

    python3 tools/prewarm_wayback.py [--pause 8]
"""

import argparse
import json
import sys
import time
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from d2d.ground_truth_db import connect  # noqa: E402
from d2d.wayback import cdx, save_cdx_cache  # noqa: E402


def incidents(db_path, start, end):
    db = connect(db_path)
    found = []
    for row in db.execute(
            "SELECT e.security_id,v.dates FROM events e JOIN event_versions v ON v.event_id=e.id "
            "WHERE v.version=(SELECT max(version) FROM event_versions w WHERE w.event_id=e.id) "
            "AND e.family='CASH_DIVIDEND'"):
        ticker = row["security_id"].split(":")[1]
        dates = json.loads(row["dates"])
        announced = dates.get("announcement_date")
        if announced and start <= date.fromisoformat(announced) <= end:
            found.append((ticker, announced))
    db.close()
    return sorted(set(found))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path, default=ROOT / "data/watchlists/jglo-us-46/ir.json")
    parser.add_argument("--db", type=Path, default=ROOT / "data/ground-truth.sqlite")
    parser.add_argument("--pause", type=float, default=8.0, help="seconds between queries")
    parser.add_argument("--only", help="comma-separated tickers")
    args = parser.parse_args()
    registry = json.loads(Path(args.registry).read_text())
    wanted = {t.strip().upper() for t in args.only.split(",")} if args.only else None
    for ticker, announced in incidents(args.db, date(2025, 12, 1), date(2026, 12, 7)):
        if wanted and ticker not in wanted:
            continue
        home = registry.get(ticker, {}).get("ir_home")
        if not home:
            continue
        host = urlsplit(home).netloc
        prefix = f"https://{host}/{announced}*"
        urls = cdx(prefix, limit=20)
        print(f"{ticker} {announced} {host}: {len(urls)}")
        for url in urls[:3]:
            print(f"   {url}")
        time.sleep(args.pause)
    save_cdx_cache()
    print(f"cache written to data/wayback-cdx.json")


if __name__ == "__main__":
    main()
