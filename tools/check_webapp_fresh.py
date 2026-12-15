#!/usr/bin/env python3
"""Exit 1 when webapp data is stale relative to the latest run/results or notes file."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.refresh_webapp import DATA, POINTER, pick_run  # noqa: E402


def main() -> None:
    if not DATA.exists():
        print("webapp/data.json missing; run python3 tools/refresh_webapp.py", file=sys.stderr)
        sys.exit(1)
    data_mtime = DATA.stat().st_mtime
    stale = []
    run = pick_run(os.environ.get("CA_RUN_DIR") or None)
    if run is not None:
        r_mtime = (run / "results.json").stat().st_mtime
        if r_mtime > data_mtime + 2:
            stale.append(f"run results newer than webapp data: {run}/results.json")
        ptr = {}
        if POINTER.exists():
            try:
                ptr = __import__("json").loads(POINTER.read_text())
            except ValueError:
                ptr = {}
        if ptr.get("run_dir") and str(run) != ptr.get("run_dir"):
            stale.append(f"webapp was built from {ptr.get('run_dir')}, latest run is {run}")
    nd = ROOT / "reports/non-dividend-llm-results-clean.jsonl"
    if nd.exists() and nd.stat().st_mtime > data_mtime + 2:
        stale.append("reports/non-dividend-llm-results-clean.jsonl newer than webapp data")
    ca = ROOT / "reports/canada-runner-results.jsonl"
    if ca.exists() and ca.stat().st_mtime > data_mtime + 2:
        stale.append("reports/canada-runner-results.jsonl newer than webapp data")
    if stale:
        print("STALE webapp data:", file=sys.stderr)
        for item in stale:
            print(" -", item, file=sys.stderr)
        print("Fix: python3 tools/refresh_webapp.py && git add webapp data/webapp-run.json && git commit -m 'Refresh webapp data'", file=sys.stderr)
        print("Or:  bash tools/push_webapp.sh   (refresh + commit + push)", file=sys.stderr)
        sys.exit(1)
    print(f"webapp data fresh ({run or 'no live run dir'})")


if __name__ == "__main__":
    main()
