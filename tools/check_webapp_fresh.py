#!/usr/bin/env python3
"""Exit 1 when webapp data is stale relative to the latest run/results or snapshot files."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.refresh_webapp import (  # noqa: E402
    DATA,
    POINTER,
    blind_mtime,
    pick_blind_run,
    pick_run,
    portable_path,
    resolve_stored_path,
    run_mtime,
)


def main() -> None:
    if not DATA.exists():
        print("webapp/data.json missing; run python3 tools/refresh_webapp.py", file=sys.stderr)
        sys.exit(1)
    data_mtime = DATA.stat().st_mtime
    stale = []
    ptr = {}
    if POINTER.exists():
        try:
            ptr = json.loads(POINTER.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            ptr = {}

    run = pick_run(os.environ.get("CA_RUN_DIR") or None)
    if run is not None:
        r_mtime = run_mtime(run)
        if r_mtime > data_mtime + 2:
            stale.append(f"run results newer than webapp data: {portable_path(run)}")
        ptr_run = resolve_stored_path(ptr.get("run_dir"))
        if ptr_run and run.resolve() != ptr_run.resolve():
            stale.append(f"webapp was built from {ptr.get('run_dir')}, latest run is {portable_path(run)}")

    blind = pick_blind_run(os.environ.get("CA_BLIND_RUN_DIR") or None)
    if blind is not None:
        b_mtime = blind_mtime(blind)
        if b_mtime > data_mtime + 2:
            stale.append(f"11-CA blind snapshot/run newer than webapp data: {portable_path(blind)}")
        ptr_blind = resolve_stored_path(ptr.get("blind_run_dir"))
        if ptr_blind and blind.resolve() != ptr_blind.resolve():
            stale.append(f"webapp blind suite built from {ptr.get('blind_run_dir')}, latest blind source is {portable_path(blind)}")

    daily_latest = ROOT / "reports/ca-daily/latest.json"
    daily_data = ROOT / "webapp/daily_data.json"
    if daily_latest.exists() and (not daily_data.exists() or daily_data.stat().st_mtime + 2 < daily_latest.stat().st_mtime):
        stale.append("US daily watch snapshot newer than webapp/daily_data.json; run tools/build_daily_webapp.py")

    for rel in (
        "reports/ca-11-blind-snapshot/evaluation.json",
        "reports/ca-11-blind-snapshot/predictions.jsonl",
        "reports/non-dividend-pit-results.jsonl",
        "reports/canada-runner-results.jsonl",
        "data/canada-gt-draft.json",
        "reports/ca-workflow-v3/latest.json",
        "data/ca-announcement-groundtruth-v3-review.json",
        "data/ca-lifecycle-groundtruth-v1.json",
        "reports/ca-gt74/review-02.json",
        "data/ca-announcement-groundtruth-v3.1-followup-02.json",
        "data/ca-gt-maintenance-current.json",
        "data/ca-announcement-groundtruth-v3.2-required-restored-03.json",
        "data/ca-lifecycle-groundtruth-v1.2-required-restored-03.json",
        "data/ca-gt74/followup-queue-03.json",
        "reports/ca-gt74/review-03.json",
    ):
        fp = ROOT / rel
        if fp.exists() and fp.stat().st_mtime > data_mtime + 2:
            stale.append(f"{rel} newer than webapp data")
    if stale:
        print("STALE webapp data:", file=sys.stderr)
        for item in stale:
            print(" -", item, file=sys.stderr)
        print("Fix: python3 tools/refresh_webapp.py && git add webapp data/webapp-run.json && git commit -m 'Refresh webapp data'", file=sys.stderr)
        print("Or:  bash tools/push_webapp.sh   (refresh + commit + push)", file=sys.stderr)
        sys.exit(1)
    print(f"webapp data fresh (div={portable_path(run) if run else 'none'}, blind={portable_path(blind) if blind else 'none'})")


if __name__ == "__main__":
    main()
