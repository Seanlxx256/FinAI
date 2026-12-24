"""Per-ticker token usage, cost and time for one discovery run.

The usage ledger already stores the tickers, tokens and cost of every model
call; the case journals store when each ticker's investigation started and
ended. This joins them so a run's cost can be read per security.

    python3 tools/per_ticker_report.py --run runs/model-local/jglo-agent-v9
"""

import argparse
import glob
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _run_window(run_dir):
    """Earliest and latest audit timestamp across the run's case journals."""
    firsts, lasts = [], []
    for path in glob.glob(str(run_dir / "case-journals" / "*.sqlite")):
        conn = sqlite3.connect(path)
        cols = [row[1] for row in conn.execute("PRAGMA table_info(batch_audit)")]
        rows = [json.loads(dict(zip(cols, row))["payload"]) for row in conn.execute("SELECT * FROM batch_audit")]
        conn.close()
        stamps = [row.get("at") for row in rows if row.get("at")]
        if stamps:
            firsts.append(min(stamps))
            lasts.append(max(stamps))
    return (min(firsts) if firsts else None), (max(lasts) if lasts else None)


def _per_case_time(run_dir):
    """Ticker -> seconds between its first and last audit entry."""
    out = {}
    for path in glob.glob(str(run_dir / "case-journals" / "*.sqlite")):
        conn = sqlite3.connect(path)
        cols = [row[1] for row in conn.execute("PRAGMA table_info(batch_audit)")]
        rows = [json.loads(dict(zip(cols, row))["payload"]) for row in conn.execute("SELECT * FROM batch_audit")]
        conn.close()
        if not rows:
            continue
        ticker = ((rows[0].get("definition") or {}).get("ticker")) or ""
        stamps = [row.get("at") for row in rows if row.get("at")]
        if not ticker or not stamps:
            continue
        from datetime import datetime
        span = datetime.fromisoformat(max(stamps)) - datetime.fromisoformat(min(stamps))
        out[ticker] = span.total_seconds()
    return out


def _usage_by_ticker(since, until):
    """Ticker -> {calls, input, output, cost_usd, llm_seconds} from the shared ledger."""
    db = ROOT / "runs" / "model-local" / "llm-usage.sqlite"
    if not db.is_file():
        return {}
    conn = sqlite3.connect(db)
    cols = [row[1] for row in conn.execute("PRAGMA table_info(llm_event)")]
    out = {}
    for row in conn.execute("SELECT * FROM llm_event"):
        event = dict(zip(cols, row))
        started = event.get("started") or ""
        if since and started < since:
            continue
        tickers = json.loads(event.get("tickers") or "[]")
        if not tickers:
            continue
        entry = out.setdefault(tickers[0], {"calls": 0, "input": 0, "output": 0,
                                            "cost_usd": 0.0, "llm_seconds": 0.0, "failed": 0})
        entry["calls"] += 1
        if event.get("state") != "succeeded":
            entry["failed"] += 1
        entry["input"] += event.get("input_tokens") or 0
        entry["output"] += event.get("output_tokens") or 0
        entry["cost_usd"] += (event.get("cost_nusd") or 0) / 1e9
        entry["llm_seconds"] += (event.get("latency_ms") or 0) / 1000
    conn.close()
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    args = parser.parse_args()
    run_dir = args.run if args.run.is_absolute() else ROOT / args.run

    since, until = _run_window(run_dir)
    case_seconds = _per_case_time(run_dir)
    usage = _usage_by_ticker(since, until)

    tickers = sorted(case_seconds)
    print(f"run: {run_dir.name}   window: {since} .. {until}")
    print(f"{'ticker':7} {'calls':>6} {'input':>8} {'output':>7} {'cost_usd':>9} {'llm_s':>7} {'total_s':>8}  notes")
    totals = {"calls": 0, "input": 0, "output": 0, "cost": 0.0, "llm": 0.0, "total": 0.0}
    for ticker in tickers:
        u = usage.get(ticker, {"calls": 0, "input": 0, "output": 0, "cost_usd": 0.0,
                               "llm_seconds": 0.0, "failed": 0})
        total = case_seconds.get(ticker, 0.0)
        note = f"{u['failed']} failed" if u["failed"] else ""
        print(f"{ticker:7} {u['calls']:>6} {u['input']:>8} {u['output']:>7} "
              f"${u['cost_usd']:>7.4f} {u['llm_seconds']:>7.0f} {total:>8.0f}  {note}")
        totals["calls"] += u["calls"]
        totals["input"] += u["input"]
        totals["output"] += u["output"]
        totals["cost"] += u["cost_usd"]
        totals["llm"] += u["llm_seconds"]
        totals["total"] += total
    print(f"{'TOTAL':7} {totals['calls']:>6} {totals['input']:>8} {totals['output']:>7} "
          f"${totals['cost']:>7.4f} {totals['llm']:>7.0f} {totals['total']:>8.0f}")
    print(f"\nprice: gpt-4.1-mini input $0.40/M, output $1.60/M  |  "
          f"cost from the ledger's cost_nusd, not recomputed")


if __name__ == "__main__":
    main()
