#!/usr/bin/env python3
"""Live targeted retest of the eight remaining C-case repair targets.

Six special-cash cases use the opt-in official OCC/MIAX notice recovery (TDG/
SWI/SIGA/ORI/COST/ETD); AXP and ABBV exercise the current issuer-origin
recovery.  Each singleton receives the same per-case budget as the pending-GT
retest.  The source cache starts empty and the runner sees ticker/date plus the
blind reference filter only.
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
OUT = ROOT / "runs/ca-final-target-retest-20261223"
CANDIDATE = ROOT / "data/ca-announcement-groundtruth-v3.5-pending-adjudicated-01.json"
MANIFEST = ROOT / "reports/ca-full229-retest-20261223/manifest.json"
MODEL_ENV = Path(r"E:\work\_UBS\combined-ca-1215\.env.ca-evidence")
CACHE = OUT / "cache"
TARGETS = {
    "CA-special-cash-08": "TDG",
    "CA-special-cash-17": "SWI",
    "CA-special-cash-18-review02-20240313": "SIGA",
    "CA-special-cash-20-review02-20251217": "ORI",
    "CA-special-cash-13-review02-20261111": "COST",
    "CA-special-cash-19-review02-20240802": "ETD",
    "CA-legacy-axp-div-2026-10-09": "AXP",
    "CA-legacy-abbv-div-2026-10-15": "ABBV",
}

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "logs").mkdir(exist_ok=True)
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    tasks = []
    for rid, ticker in TARGETS.items():
        task_id = manifest["reference_task_ids"][rid]
        tasks.append({"reference_id": rid, "task_id": task_id, "ticker": ticker,
                      "out": str(OUT / task_id)})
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
            "--exchange-notices",
            "--max-model-calls", "8",
            "--max-model-tokens", "20000",
            "--max-research-actions", "4",
            "--max-research-plans", "2",
            "--max-research-seconds", "30",
        ]
        with log.open("w", encoding="utf-8") as fh:
            try:
                proc = subprocess.run(
                    args, cwd=str(ROOT), env=env, stdout=fh, stderr=subprocess.STDOUT,
                    timeout=240,
                )
                result = {"reference_id": task["reference_id"], "task_id": task["task_id"],
                          "ticker": task["ticker"],
                          "returncode": proc.returncode,
                          "status": "COMPLETED" if proc.returncode == 0 else "FAILED",
                          "seconds": round(time.monotonic() - begin, 2),
                          "log": str(log.relative_to(ROOT))}
            except subprocess.TimeoutExpired:
                result = {"reference_id": task["reference_id"], "task_id": task["task_id"],
                          "ticker": task["ticker"], "returncode": None,
                          "status": "TIMEOUT", "seconds": round(time.monotonic() - begin, 2),
                          "log": str(log.relative_to(ROOT))}
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return result

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        for result in pool.map(run, tasks):
            statuses.append(result)
    summary = {
        "kind": "TARGETED_FINAL_REPAIR_RETEST",
        "scope": len(tasks),
        "targets": TARGETS,
        "groundtruth": str(CANDIDATE.relative_to(ROOT)),
        "source_cache_started_empty": True,
        "model": "deepseek-v4.1-flash",
        "transport": "windows_curl",
        "exchange_notices": True,
        "per_case_budget": {"max_model_calls": 8, "max_model_tokens": 20000,
                            "max_research_actions": 4, "max_research_plans": 2,
                            "max_research_seconds": 30, "process_timeout_seconds": 240},
        "workers": 2,
        "wall_seconds": round(time.time() - started, 2),
        "statuses": statuses,
    }
    (OUT / "batch-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("scope", "wall_seconds", "workers")}, ensure_ascii=False), flush=True)

if __name__ == "__main__":
    main()
