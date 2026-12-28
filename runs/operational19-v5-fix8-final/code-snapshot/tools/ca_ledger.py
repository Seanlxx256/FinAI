#!/usr/bin/env python3
"""Query the CA evidence ledger: state / as-of / changes / event."""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from d2d import ledger


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(ROOT / "data/ca_ledger/ledger.sqlite"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("state")
    p_as = sub.add_parser("as-of"); p_as.add_argument("known_at")
    p_ch = sub.add_parser("changes"); p_ch.add_argument("--since"); p_ch.add_argument("--event")
    p_ev = sub.add_parser("event"); p_ev.add_argument("event_key")
    args = ap.parse_args()
    conn = ledger.connect(args.db)
    if args.cmd == "state":
        print(json.dumps(ledger.current_state(conn), indent=2, ensure_ascii=False))
    elif args.cmd == "as-of":
        print(json.dumps(ledger.as_of(conn, args.known_at), indent=2, ensure_ascii=False))
    elif args.cmd == "changes":
        print(json.dumps(ledger.change_log(conn, args.since, args.event), indent=2, ensure_ascii=False))
    elif args.cmd == "event":
        ev = conn.execute("SELECT * FROM events WHERE event_key=?", (args.event,)).fetchone()
        if not ev:
            print("not found", file=sys.stderr); sys.exit(1)
        versions = [dict(r) for r in conn.execute("SELECT * FROM event_versions WHERE event_key=? ORDER BY version", (args.event,))]
        obs = [dict(r) for r in conn.execute("SELECT * FROM observations WHERE event_key=? ORDER BY obs_id", (args.event,))]
        print(json.dumps({"event": dict(ev), "versions": versions, "observations": obs,
                          "changes": ledger.change_log(conn, event_key=args.event)}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
