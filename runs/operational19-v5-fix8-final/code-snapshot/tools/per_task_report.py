"""Per-task duration, token usage and cost for an incident run.

Each incident runs in its own directory with a case journal whose audit entries
carry timestamps; the shared LLM ledger carries the ticker, tokens and nano-USD
cost of every model call. Joining them by time window gives per-task numbers.

    python3 tools/per_task_report.py --run runs/model-local/incidents-v6-first20
"""

import argparse
import glob
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def case_window(path):
    conn = sqlite3.connect(path)
    cols = [row[1] for row in conn.execute("PRAGMA table_info(batch_audit)")]
    rows = [json.loads(dict(zip(cols, row))["payload"]) for row in conn.execute("SELECT * FROM batch_audit")]
    conn.close()
    if not rows:
        return None
    ticker = ((rows[0].get("definition") or {}).get("ticker")) or ""
    stamps = sorted(row["at"] for row in rows if row.get("at"))
    planned = sum(1 for row in rows if row.get("action") == "planned")
    reviewed = sum(1 for row in rows if row.get("action") in ("candidate_reviewed",))
    criticised = sum(1 for row in rows if row.get("action") == "step_critic")
    return {"ticker": ticker, "start": stamps[0], "end": stamps[-1],
            "steps": planned, "reviews": reviewed, "critics": criticised}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--ledger", type=Path, default=ROOT / "runs" / "model-local" / "llm-usage.sqlite")
    args = parser.parse_args()
    run = args.run if args.run.is_absolute() else ROOT / args.run

    tasks = []
    for journal in sorted(glob.glob(str(run / "*" / "case-journals" / "*.sqlite"))):
        window = case_window(journal)
        if window:
            window["task"] = Path(journal).parents[1].name
            tasks.append(window)

    events = []
    if args.ledger.is_file():
        conn = sqlite3.connect(args.ledger)
        cols = [row[1] for row in conn.execute("PRAGMA table_info(llm_event)")]
        events = [dict(zip(cols, row)) for row in conn.execute("SELECT * FROM llm_event")]
        conn.close()

    print(f"{'task':26} {'steps':>5} {'critic':>6} {'calls':>6} {'in':>7} {'out':>6} "
          f"{'cost_usd':>9} {'llm_s':>7} {'total_s':>8}")
    totals = dict(calls=0, tin=0, tout=0, cost=0.0, llm=0.0, total=0.0)
    for task in sorted(tasks, key=lambda t: t["start"]):
        start, end = datetime.fromisoformat(task["start"]), datetime.fromisoformat(task["end"])
        mine = [e for e in events
                if (e.get("started") or "") >= task["start"] and (e.get("started") or "") <= task["end"]]
        calls = len(mine)
        tin = sum(e.get("input_tokens") or 0 for e in mine)
        tout = sum(e.get("output_tokens") or 0 for e in mine)
        cost = sum((e.get("cost_nusd") or 0) / 1e9 for e in mine)
        llm_s = sum((e.get("latency_ms") or 0) / 1000 for e in mine)
        total = (end - start).total_seconds()
        print(f"{task['task']:26} {task['steps']:>5} {task['critics']:>6} {calls:>6} {tin:>7} {tout:>6} "
              f"${cost:>8.4f} {llm_s:>7.0f} {total:>8.0f}")
        totals["calls"] += calls
        totals["tin"] += tin
        totals["tout"] += tout
        totals["cost"] += cost
        totals["llm"] += llm_s
        totals["total"] += total
    print(f"{'TOTAL':26} {'':>5} {'':>6} {totals['calls']:>6} {totals['tin']:>7} {totals['tout']:>6} "
          f"${totals['cost']:>8.4f} {totals['llm']:>7.0f} {totals['total']:>8.0f}")
    print("\ncost = ledger cost_nusd (gpt-4.1-mini input $0.40/M, output $1.60/M); "
          "total_s = case-journal first-to-last audit entry")


if __name__ == "__main__":
    main()
