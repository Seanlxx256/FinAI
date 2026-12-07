"""Pin the original document bytes for ground-truth events into the store.

Fetches each event's source_url, computes the SHA-256 of the raw bytes and writes
it back to the documents table. A fetch failure is recorded as the access outcome
so a source gap stays visible instead of being silently dropped.

Run from the repository root::

    python3 tools/pin_documents.py [--ticker AAPL --ticker MSFT ...]
"""

import argparse
import hashlib
import ssl
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from d2d.ground_truth_db import connect

DB = ROOT / "data/ground-truth.sqlite"


def _context():
    ctx = ssl.create_default_context()
    if Path("/etc/ssl/cert.pem").is_file():
        ctx.load_verify_locations(cafile="/etc/ssl/cert.pem")
    return ctx


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "CA research signoff test@example.com"})
    with urllib.request.urlopen(req, timeout=20, context=_context()) as resp:
        return resp.read()


def pin(db, event_id):
    doc = db.execute("SELECT id, url FROM documents WHERE id=?", (f"doc:{event_id}",)).fetchone()
    if doc is None:
        return {"event_id": event_id, "outcome": "no_document"}
    try:
        body = fetch(doc["url"])
        sha = hashlib.sha256(body).hexdigest()
        captured = datetime.now(timezone.utc).isoformat(timespec="seconds")
        db.execute("UPDATE documents SET sha256=?, captured_at=? WHERE id=?",
                   (sha, captured, doc["id"]))
        db.commit()
        return {"event_id": event_id, "outcome": "OK", "sha256": sha, "bytes": len(body)}
    except urllib.error.HTTPError as exc:
        return {"event_id": event_id, "outcome": f"HTTP_{exc.code}"}
    except Exception as exc:  # noqa: BLE001 - report any fetch failure as a gap
        return {"event_id": event_id, "outcome": type(exc).__name__}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DB)
    parser.add_argument("--ticker", action="append", default=[],
                        help="pin all dividend events of this ticker")
    args = parser.parse_args()

    db = connect(args.db)
    if args.ticker:
        ids = [r["id"] for r in db.execute(
            "SELECT DISTINCT e.id FROM events e JOIN event_versions v ON v.event_id=e.id "
            "WHERE e.family='CASH_DIVIDEND' AND e.security_id IN ("
            + ",".join("?" for _ in args.ticker) + ")",
            [f"US:{t}:COMMON" for t in args.ticker])]
    else:
        ids = [r["id"] for r in db.execute(
            "SELECT DISTINCT id FROM events WHERE family='CASH_DIVIDEND'")]

    results = [pin(db, eid) for eid in ids]
    db.close()

    for r in results:
        if r["outcome"] == "OK":
            print(f"OK    {r['event_id']}  {r['sha256'][:16]}  {r['bytes']}B")
        else:
            print(f"GAP   {r['event_id']}  {r['outcome']}")
    ok = sum(1 for r in results if r["outcome"] == "OK")
    print(f"pinned {ok}/{len(results)}")


if __name__ == "__main__":
    main()
