"""Plan missing sessions and optionally collect them using the normal daily runner."""
import argparse
import json
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

from run_ca_daily_batch import DEFAULT_SNAPSHOT, ROOT, is_us_market_holiday, latest_us_session


def plan(start, end, overlap, directory=DEFAULT_SNAPSHOT):
    days = []
    missing = []
    for i in range((end - start).days + 1):
        day = start + timedelta(days=i)
        if day.weekday() >= 5 or is_us_market_holiday(day):
            continue
        days.append(day)
        try:
            snapshot = json.loads((directory / str(day) / "summary.json").read_text(encoding="utf-8"))
            if (snapshot.get("us_session_date") == str(day) and snapshot.get("status") == "COMPLETE"
                    and snapshot.get("schema_version") == "ca-daily-watch-v1"):
                continue
        except (ValueError, OSError):
            pass
        missing.append(day)
    return sorted(set(missing + (days[-overlap:] if overlap else [])))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=date.fromisoformat, required=True)
    parser.add_argument("--end", type=date.fromisoformat, default=latest_us_session())
    parser.add_argument("--overlap", type=int, default=0, help="Rescan this many recent sessions")
    parser.add_argument("--model-env", type=Path, default=ROOT / ".env.ca-evidence")
    parser.add_argument("--execute", action="store_true", help="Confirm model-backed full-pool runs")
    args = parser.parse_args()
    if args.start > args.end or args.end > latest_us_session() or args.overlap < 0:
        parser.error("Use a completed date range and nonnegative overlap")
    days = plan(args.start, args.end, args.overlap)
    print(f"{len(days)} full-pool days:", *days, flush=True)
    if not args.execute:
        return 0
    failed = []
    for day in days:
        rc = subprocess.run([sys.executable, str(ROOT / "tools/run_ca_daily_batch.py"), "--as-of",
                             str(day), "--force", "--model-env", str(args.model_env)], cwd=ROOT).returncode
        if rc:
            failed.append(day)
            break
    if failed:
        print("Stopped at incomplete session. Re-run to retry:", *failed)
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
