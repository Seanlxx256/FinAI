"""Run the ground-truth dividend incidents as point-in-time tasks.

Each task is (ticker, announcement_date). The agent is given only those two
parameters plus a narrow window around the announcement; it must return the
corporate action with amount, record date and payment date. A task succeeds only
when all three fields match the ground truth.

    python3 tools/run_incident_tasks.py --out runs/model-local/incidents-v1 \
        --research-policy agent --model auto
"""

import argparse
import json
import subprocess
import sys
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from d2d.ground_truth_db import connect


def load_incidents(db_path, start, end):
    db = connect(db_path)
    incidents = []
    for row in db.execute(
            "SELECT e.security_id, v.dates, v.terms FROM events e "
            "JOIN event_versions v ON v.event_id=e.id "
            "WHERE v.version=(SELECT max(version) FROM event_versions w WHERE w.event_id=e.id) "
            "AND e.family='CASH_DIVIDEND'"):
        ticker = row["security_id"].split(":")[1]
        dates, terms = json.loads(row["dates"]), json.loads(row["terms"])
        announced = dates.get("announcement_date")
        if not announced or not (start <= date.fromisoformat(announced) <= end):
            continue
        incidents.append({
            "ticker": ticker,
            "announcement_date": announced,
            "amount": str(terms.get("amount_per_share")),
            "record_date": dates.get("record_date"),
            "payment_date": dates.get("payment_date"),
        })
    db.close()
    return sorted(incidents, key=lambda item: (item["ticker"], item["announcement_date"]))


def _amount(value):
    try:
        return Decimal(str(value)).normalize()
    except (InvalidOperation, ValueError, TypeError):
        return None


def evaluate(candidate_dir, incident):
    """True when one candidate matches all three ground-truth fields."""
    db_path = Path(candidate_dir) / "events.sqlite"
    if not db_path.is_file():
        return False, "no run"
    import sqlite3
    conn = sqlite3.connect(db_path)
    found = []
    for ticker, metadata in conn.execute(
            "SELECT ticker, metadata FROM discovery_candidate WHERE ticker=?", (incident["ticker"],)):
        payload = json.loads(metadata)
        fields = {s["field"]: s["value"] for s in payload.get("field_suggestions", [])}
        found.append(fields)
    conn.close()
    for fields in found:
        if (_amount(fields.get("distribution_amount")) == _amount(incident["amount"])
                and fields.get("record_date") == incident["record_date"]
                and fields.get("pay_date") == incident["payment_date"]):
            return True, found
    return False, found


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--db", type=Path, default=ROOT / "data/ground-truth.sqlite")
    parser.add_argument("--start", type=date.fromisoformat, default=date(2025, 12, 1))
    parser.add_argument("--end", type=date.fromisoformat, default=date(2026, 12, 7))
    parser.add_argument("--research-policy", default="agent")
    parser.add_argument("--model", default="auto")
    parser.add_argument("--max-model-calls", type=int, default=40)
    parser.add_argument("--max-model-tokens", type=int, default=60000)
    parser.add_argument("--only", help="comma-separated tickers to run")
    parser.add_argument("--skip-run", action="store_true", help="evaluate existing runs only")
    args = parser.parse_args()

    incidents = load_incidents(args.db, args.start, args.end)
    if args.only:
        wanted = {t.strip().upper() for t in args.only.split(",")}
        incidents = [i for i in incidents if i["ticker"] in wanted]
    print(f"{len(incidents)} incidents")

    results = []
    for index, incident in enumerate(incidents, 1):
        slug = f"{incident['ticker']}-{incident['announcement_date']}"
        target = args.out / slug
        if not args.skip_run:
            announced = date.fromisoformat(incident["announcement_date"])
            command = [
                sys.executable, str(ROOT / "tools" / "run_independent_discovery.py"),
                "--ticker", incident["ticker"],
                "--registry", str(ROOT / "data" / "watchlists" / "jglo-us-46"),
                "--query", "window",
                "--start", (announced - timedelta(days=1)).isoformat(),
                "--end", (announced + timedelta(days=3)).isoformat(),
                "--out", str(target),
                "--research-policy", args.research_policy,
                "--model", args.model,
                "--max-model-calls", str(args.max_model_calls),
                "--max-model-tokens", str(args.max_model_tokens),
                "--web-search", "off",
                "--max-filings", "4", "--max-docs", "2",
                "--max-research-actions", "20", "--max-research-seconds", "120",
            ]
            subprocess.run(command, capture_output=True, text=True)
        ok, got = evaluate(target, incident)
        results.append({**incident, "success": ok, "got": got})
        print(f"[{index:2}/{len(incidents)}] {'PASS' if ok else 'FAIL'} {slug:24} "
              f"want={incident['amount']}/{incident['record_date']}/{incident['payment_date']} "
              f"got={[{k: f.get(k) for k in ('distribution_amount', 'record_date', 'pay_date')} for f in got][:2]}")

    passed = sum(item["success"] for item in results)
    print(f"\nsuccess: {passed}/{len(results)} = {passed / len(results):.1%}" if results else "no incidents")
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2))
    print("wrote", args.out / "results.json")


if __name__ == "__main__":
    main()
