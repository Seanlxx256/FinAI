"""Live progress for a running discovery batch.

Prints completed/in-progress ticker counts plus every candidate found so far
(ticker, amount, record date, declaration date). When the ground-truth store is
available it also marks each candidate against the expected value.

Run from the repository root::

    python3 tools/live_progress.py [--run runs/model-local/jglo-rules-recall] [--db data/ground-truth.sqlite]
"""

import argparse
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _total(run_dir):
    proto = run_dir / "protocol.json"
    if proto.is_file():
        data = json.loads(proto.read_text())
        if isinstance(data.get("symbols"), list):
            return len(data["symbols"])
    registry = run_dir / "issuer-registry.json"
    if registry.is_file():
        data = json.loads(registry.read_text())
        if isinstance(data, dict) and data:
            return len(data)
    universe = ROOT / "data/watchlists/jglo-us-46/universe.txt"
    if universe.is_file():
        return len(universe.read_text().split())
    return None


def _expected(db_path):
    if not Path(db_path).is_file():
        return {}
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    out = {}
    for r in conn.execute(
            "SELECT e.security_id, v.dates, v.terms FROM events e "
            "JOIN event_versions v ON v.event_id=e.id "
            "WHERE v.version=(SELECT max(version) FROM event_versions w WHERE w.event_id=e.id) "
            "AND e.family='CASH_DIVIDEND'"):
        ticker = r["security_id"].split(":")[1]
        dates, terms = json.loads(r["dates"]), json.loads(r["terms"])
        amount = terms.get("amount_per_share")
        if amount is not None:
            out.setdefault(ticker, []).append(
                {"amount": str(amount), "record_date": dates.get("record_date")})
    conn.close()
    return out


def _candidates(run_dir):
    db = run_dir / "events.sqlite"
    if not db.is_file():
        return []
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    rows = []
    for r in conn.execute("SELECT ticker, metadata FROM discovery_candidate ORDER BY ticker"):
        m = json.loads(r["metadata"])
        amt = next((s["value"] for s in m.get("field_suggestions", [])
                    if s["field"] == "distribution_amount"), None)
        rec = next((s["value"] for s in m.get("field_suggestions", [])
                    if s["field"] == "record_date"), None)
        rows.append({"ticker": r["ticker"], "amount": amt, "record": rec,
                     "declared": m.get("publication_date")})
    conn.close()
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, default=ROOT / "runs/model-local/jglo-rules-recall")
    parser.add_argument("--db", type=Path, default=ROOT / "data/ground-truth.sqlite")
    args = parser.parse_args()

    run = args.run
    if not run.is_dir():
        print(f"run directory not found: {run}")
        sys.exit(1)

    journals = run / "case-journals"
    done_files = list(journals.glob("*.sqlite")) if journals.is_dir() else []
    done = len(done_files)
    done_stems = {p.stem for p in done_files}
    # A lock without its journal is a ticker still in flight; stale locks from
    # completed tickers must not count.
    locks = len([p for p in journals.glob("*.lock")
                 if p.stem not in done_stems]) if journals.is_dir() else 0
    total = _total(run) or 46

    bar = "█" * done + "░" * max(0, total - done)
    print(f"进度: {bar}  {done}/{total}  (完成 {done} · 进行中 {locks})")
    print()

    candidates = _candidates(run)
    expected = _expected(args.db)
    if not candidates:
        print("候选: 暂无")
        return
    print(f"实时候选 ({len(candidates)}):")
    for c in candidates:
        ticker = c["ticker"]
        want = [e for e in expected.get(ticker, [])
                if e["amount"] == c["amount"] and e["record_date"] == c["record"]]
        mark = "✓ 对" if want else ("✗ 不符" if expected.get(ticker) else "? 无真值")
        print(f"  {ticker:5}  ${str(c['amount']):>6}  record {c['record'] or '-':10}  decl {c['declared'] or '-':10}  {mark}")
    if expected:
        wrong = [c for c in candidates if not any(
            e["amount"] == c["amount"] and e["record_date"] == c["record"]
            for e in expected.get(c["ticker"], []))]
        print(f"\n对得上真值: {len(candidates) - len(wrong)}/{len(candidates)}")


if __name__ == "__main__":
    main()
