#!/usr/bin/env python3
"""Refresh webapp/data.json + data.js from the latest (or specified) dividend run.

Run after a benchmark run, or let `run_incident_tasks.py` call it automatically
for full (>=30 case) runs.  Writes data/webapp-run.json so the freshness check
and the pre-push hook know which run the webapp bundle reflects.  When no live
/tmp run dir exists (ephemeral), falls back to the committed rows snapshot in
reports/run-snapshot-2026-12-16/ so refresh/push stays reproducible from the repo.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POINTER = ROOT / "data/webapp-run.json"
DATA = ROOT / "webapp/data.json"

CANDIDATES = ["/tmp/full40_auto", "/tmp/full40final"]
SNAPSHOT_DIR = ROOT / "reports/run-snapshot-2026-12-16"
SNAPSHOT_DIV_ROWS = SNAPSHOT_DIR / "dividend-webapp-rows.json"


def run_results_file(run: Path) -> Path:
    """results.json for a live run dir, or the committed rows snapshot for the snapshot dir."""
    p = run / "results.json"
    return p if p.exists() else run / "dividend-webapp-rows.json"


def run_mtime(run: Path) -> float:
    return run_results_file(run).stat().st_mtime


def candidate_runs(explicit: str | None = None) -> list[Path]:
    out: list[Path] = []

    def add(value):
        if not value:
            return
        p = Path(value).expanduser()
        if p not in out and (p / "results.json").exists():
            out.append(p)

    add(explicit)
    add(os.environ.get("CA_RUN_DIR"))
    if POINTER.exists():
        try:
            add(json.loads(POINTER.read_text()).get("run_dir"))
        except (ValueError, OSError):
            pass
    for p in CANDIDATES:
        add(p)
    for p in sorted(Path("/tmp").glob("full40*")):
        add(str(p))
    return out


def pick_run(explicit: str | None = None) -> Path | None:
    runs = candidate_runs(explicit)
    if explicit:
        p = Path(explicit).expanduser()
        if p in runs or (p.resolve() == SNAPSHOT_DIR.resolve() and SNAPSHOT_DIV_ROWS.exists()):
            return p
    if runs:
        return max(runs, key=run_mtime)
    # No live run dir (e.g. /tmp was cleaned): fall back to the committed run snapshot.
    if SNAPSHOT_DIV_ROWS.exists():
        return SNAPSHOT_DIR
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", default="")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()
    runs = candidate_runs(args.run_dir or None)
    if args.list:
        for p in runs:
            print(p, (p / "results.json").stat().st_mtime)
        return
    run = pick_run(args.run_dir or None)
    if run is None:
        print("no dividend run with results.json found (set CA_RUN_DIR or --run-dir)", file=sys.stderr)
        sys.exit(2)
    env = dict(os.environ, CA_RUN_DIR=str(run))
    proc = subprocess.run([sys.executable, str(ROOT / "webapp/build_data.py")],
                          cwd=str(ROOT), env=env, capture_output=True, text=True)
    if proc.returncode != 0:
        print(proc.stdout[-800:], file=sys.stderr)
        print(proc.stderr[-800:], file=sys.stderr)
        sys.exit(proc.returncode)
    data = json.loads(DATA.read_text())
    summary = data.get("summary") or {}
    pointer = {
        "run_dir": str(run),
        "results_mtime": run_mtime(run),
        "refreshed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "generated_from": data.get("generated_from", ""),
        "rows": len(data.get("rows") or []),
        "summary": {k: summary.get(k) for k in (
            "benchmark_cases", "pass", "avg_duration_s", "avg_calls", "total_calls",
            "total_tokens", "total_cost_usd", "avg_cost_usd", "avg_confidence")},
    }
    # Keep refreshed_at stable when nothing else changed, so repeated pushes/checks do
    # not create timestamp-only commits.
    if POINTER.exists():
        try:
            old = json.loads(POINTER.read_text())
            keys = ("run_dir", "results_mtime", "generated_from", "rows", "summary")
            if old.get("refreshed_at") and all(old.get(k) == pointer.get(k) for k in keys):
                pointer["refreshed_at"] = old["refreshed_at"]
        except (ValueError, OSError):
            pass
    POINTER.parent.mkdir(parents=True, exist_ok=True)
    POINTER.write_text(json.dumps(pointer, ensure_ascii=False, indent=1) + "\n")

    print(proc.stdout.strip())
    kind = "live run" if (run / "results.json").exists() else "committed run snapshot"
    print(f"webapp refreshed from {run} ({kind}) | pointer: {POINTER.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
