#!/usr/bin/env python3
"""Final rerun of the 15 gt_pending references after the targeted code fixes.

Each reference gets its own singleton model budget, matching the full batch
configuration.  The source cache is empty at the start of this targeted rerun.
The runner receives ticker/date plus the blind GT filter only; GT values and
URLs are never passed to the agent.
"""
from __future__ import annotations

import concurrent.futures
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/ca-pending-gt-retest-final-matched-20261223"
CANDIDATE = ROOT / "data/ca-announcement-groundtruth-v3.5-pending-adjudicated-01.json"
MANIFEST = ROOT / "reports/ca-full229-retest-20261223/manifest.json"
DECISIONS = ROOT / "reports/ca-gt-pending-review-20261223/decisions.json"
MODEL_ENV = Path(r"E:\work\_UBS\combined-ca-1215\.env.ca-evidence")
CACHE = OUT / "cache"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "logs").mkdir(exist_ok=True)
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    decisions = json.loads(DECISIONS.read_text(encoding="utf-8"))["decisions"]
    tasks = []
    for rid in decisions:
        task_id = manifest["reference_task_ids"][rid]
        tasks.append({"reference_id": rid, "task_id": task_id, "out": str(OUT / task_id)})
    env = dict(os.environ)
    env["CA_EVIDENCE_MODEL_TRANSPORT"] = "windows_curl"
    env["PYTHONIOENCODING"] = "utf-8"
    started = time.time()
    statuses = []

    def run(task):
        begin = time.monotonic()
        log = OUT / "logs" / (task["task_id"] + ".log")
        args = [
            sys.executable, "tools/run_ca_blind_agent.py",
            "--groundtruth", str(CANDIDATE),
            "--out-dir", task["out"],
            "--cache-dir", str(CACHE),
            "--reference-id", task["reference_id"],
            "--model", "required",
            "--model-env", str(MODEL_ENV),
            "--max-model-calls", "8",
            "--max-model-tokens", "20000",
            "--max-research-actions", "4",
            "--max-research-plans", "2",
            "--max-research-seconds", "30",
            "--max-filings", "8",
            "--max-docs", "12",
            "--max-families", "11",
            "--max-sec-requests", "35",
        ]
        with log.open("w", encoding="utf-8") as fh:
            try:
                proc = subprocess.run(
                    args, cwd=str(ROOT), env=env, stdout=fh, stderr=subprocess.STDOUT,
                    timeout=240,
                )
                result = {"reference_id": task["reference_id"], "task_id": task["task_id"],
                          "returncode": proc.returncode, "status": "COMPLETED" if proc.returncode == 0 else "FAILED",
                          "seconds": round(time.monotonic() - begin, 2), "log": str(log.relative_to(ROOT))}
            except subprocess.TimeoutExpired:
                result = {"reference_id": task["reference_id"], "task_id": task["task_id"],
                          "returncode": None, "status": "TIMEOUT",
                          "seconds": round(time.monotonic() - begin, 2), "log": str(log.relative_to(ROOT))}
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return result

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        for result in pool.map(run, tasks):
            statuses.append(result)
    summary = {
        "kind": "TARGETED_GT_PENDING_RETEST_FINAL_MATCHED_CAPS_AFTER_REPAIRS",
        "scope": len(tasks),
        "groundtruth": str(CANDIDATE.relative_to(ROOT)),
        "source_cache_started_empty": True,
        "model": "deepseek-v4.1-flash",
        "transport": "windows_curl",
        "per_case_budget": {"max_model_calls": 8, "max_model_tokens": 20000,
                            "max_research_actions": 4, "max_research_plans": 2,
                            "max_research_seconds": 30, "process_timeout_seconds": 240},
        "capture_caps": {"max_filings": 8, "max_docs": 12, "max_families": 11, "max_sec_requests": 35},
        "workers": 2,
        "wall_seconds": round(time.time() - started, 2),
        "statuses": statuses,
    }
    (OUT / "batch-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("scope", "wall_seconds", "workers")}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
