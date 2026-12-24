#!/usr/bin/env python3
"""Refresh webapp/data.json + data.js from the latest (or specified) CA runs.

Supports both:
  1. The 11-CA Blind Engine (`reports/ca-11-blind-snapshot/` or `--blind-dir` / `CA_BLIND_RUN_DIR`)
  2. Legacy 40-case US dividend run (`--run-dir` / `CA_RUN_DIR`, falling back to `reports/run-snapshot-2026-12-16/`)

Writes data/webapp-run.json so the freshness check and pre-push hook know which runs
the webapp bundle reflects. All repo-internal paths are stored as portable POSIX paths.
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
CA11_SNAPSHOT_DIR = ROOT / "reports/ca-11-blind-snapshot"
CA11_LIVE_DEFAULT = ROOT / "runs/ca-blind-full-v2.2-sameday"


def portable_path(p: Path) -> str:
    try:
        return p.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return str(p)


def resolve_stored_path(value: str | None) -> Path | None:
    if not value:
        return None
    p = Path(value).expanduser()
    if not p.is_absolute():
        p = ROOT / p
    return p


def run_results_file(run: Path) -> Path:
    """results.json for a live run dir, or the committed rows snapshot for the snapshot dir."""
    p = run / "results.json"
    return p if p.exists() else run / "dividend-webapp-rows.json"


def run_mtime(run: Path) -> float:
    return run_results_file(run).stat().st_mtime


def is_valid_blind_dir(p: Path) -> bool:
    return (p / "predictions.jsonl").exists() and (p / "evaluation.json").exists()


def blind_mtime(blind_dir: Path) -> float:
    mtimes = [
        fp.stat().st_mtime
        for fp in (blind_dir / "predictions.jsonl", blind_dir / "evaluation.json")
        if fp.exists()
    ]
    return max(mtimes) if mtimes else 0.0


def candidate_runs(explicit: str | None = None) -> list[Path]:
    out: list[Path] = []

    def add(value):
        if not value:
            return
        p = resolve_stored_path(str(value))
        if p and p not in out and (p / "results.json").exists():
            out.append(p)

    add(explicit)
    add(os.environ.get("CA_RUN_DIR"))
    if POINTER.exists():
        try:
            add(json.loads(POINTER.read_text(encoding="utf-8")).get("run_dir"))
        except (ValueError, OSError):
            pass
    for p in CANDIDATES:
        add(p)
    tmp_dir = Path("/tmp")
    if tmp_dir.exists():
        for p in sorted(tmp_dir.glob("full40*")):
            add(str(p))
    return out


def pick_run(explicit: str | None = None) -> Path | None:
    runs = candidate_runs(explicit)
    if explicit:
        p = resolve_stored_path(explicit)
        if p and (p in runs or (p.resolve() == SNAPSHOT_DIR.resolve() and SNAPSHOT_DIV_ROWS.exists())):
            return p
    if runs:
        return max(runs, key=run_mtime)
    # No live run dir (e.g. /tmp was cleaned): fall back to the committed run snapshot.
    if SNAPSHOT_DIV_ROWS.exists():
        return SNAPSHOT_DIR
    return None


def pick_blind_run(explicit: str | None = None) -> Path | None:
    for raw in (explicit, os.environ.get("CA_BLIND_RUN_DIR")):
        p = resolve_stored_path(raw)
        if p and is_valid_blind_dir(p):
            return p
    # The committed webapp pointer identifies the currently published CA11
    # source (the clean live baseline since 2026-12-24).  Honour it before the
    # historical diagnostic snapshot so a normal refresh/check uses the source
    # that webapp/data.json was actually built from.
    if POINTER.exists():
        try:
            p = resolve_stored_path(json.loads(POINTER.read_text(encoding="utf-8")).get("blind_run_dir"))
            if p and is_valid_blind_dir(p):
                return p
        except (ValueError, OSError):
            pass
    if is_valid_blind_dir(CA11_SNAPSHOT_DIR):
        return CA11_SNAPSHOT_DIR
    if is_valid_blind_dir(CA11_LIVE_DEFAULT):
        return CA11_LIVE_DEFAULT
    return None


def refresh_webapp(run_dir: str | None = None, blind_dir: str | None = None) -> dict:
    run = pick_run(run_dir)
    if run is None:
        print("no dividend run with results.json found (set CA_RUN_DIR or --run-dir)", file=sys.stderr)
        sys.exit(2)
    blind = pick_blind_run(blind_dir)
    env = dict(os.environ, CA_RUN_DIR=str(run))
    if blind is not None:
        env["CA_BLIND_RUN_DIR"] = str(blind)
    proc = subprocess.run(
        [sys.executable, str(ROOT / "webapp/build_data.py")],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        print(proc.stdout[-800:], file=sys.stderr)
        print(proc.stderr[-800:], file=sys.stderr)
        sys.exit(proc.returncode)
    data = json.loads(DATA.read_text(encoding="utf-8"))
    summary = data.get("summary") or {}
    ca11 = summary.get("ca11_blind") or {}
    pointer = {
        "run_dir": portable_path(run),
        "results_mtime": run_mtime(run),
        "blind_run_dir": portable_path(blind) if blind is not None else "",
        "blind_mtime": blind_mtime(blind) if blind is not None else 0.0,
        "refreshed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "generated_from": data.get("generated_from", ""),
        "rows": len(data.get("rows") or []),
        "summary": {k: summary.get(k) for k in (
            "benchmark_cases", "pass", "avg_duration_s", "avg_calls", "total_calls",
            "total_tokens", "total_cost_usd", "avg_cost_usd", "avg_confidence")},
        "ca11_blind": {k: ca11.get(k) for k in (
            "events", "event_found", "event_recall", "value_hits", "value_total",
            "value_accuracy", "strict_explicit_value_hits", "strict_explicit_value_total",
            "strict_explicit_value_accuracy", "status_hits", "status_total",
            "status_accuracy", "fabricated_fields", "total_calls", "total_tokens")} if ca11 else {},
    }
    # Keep refreshed_at stable when nothing else changed, so repeated pushes/checks do
    # not create timestamp-only commits.
    if POINTER.exists():
        try:
            old = json.loads(POINTER.read_text(encoding="utf-8"))
            keys = ("run_dir", "results_mtime", "blind_run_dir", "blind_mtime",
                    "generated_from", "rows", "summary", "ca11_blind")
            if old.get("refreshed_at") and all(old.get(k) == pointer.get(k) for k in keys):
                pointer["refreshed_at"] = old["refreshed_at"]
        except (ValueError, OSError):
            pass
    POINTER.parent.mkdir(parents=True, exist_ok=True)
    POINTER.write_text(json.dumps(pointer, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    print(proc.stdout.strip())
    kind = "live run" if (run / "results.json").exists() else "committed run snapshot"
    blind_desc = f" + blind={portable_path(blind)}" if blind is not None else ""
    print(f"webapp refreshed from {portable_path(run)} ({kind}){blind_desc} | pointer: {POINTER.relative_to(ROOT).as_posix()}")
    return pointer


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", default="")
    ap.add_argument("--blind-dir", default="", help="11-CA blind run or snapshot dir (default: reports/ca-11-blind-snapshot)")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()
    runs = candidate_runs(args.run_dir or None)
    if args.list:
        for p in runs:
            print(p, (p / "results.json").stat().st_mtime)
        blind = pick_blind_run(args.blind_dir or None)
        if blind:
            print("blind:", blind, blind_mtime(blind))
        return
    refresh_webapp(run_dir=args.run_dir or None, blind_dir=args.blind_dir or None)


if __name__ == "__main__":
    main()
