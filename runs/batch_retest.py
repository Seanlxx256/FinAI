"""Run the pre-registered CA announcement retest batches with sealed GT.

This driver only supplies ticker/date through the existing blind runner's
groundtruth loading boundary; GT references stay on the evaluation side.
It runs each case once, in its own process, with the budgets recorded in the
batch manifest. No retry or sample replacement is performed.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import shutil
import subprocess
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(r"E:\work\_UBS\combined-ca-1218")
PY = r"D:\still\anaconda3\python.exe"
MODEL_ENV = Path(r"E:\work\_UBS\combined-ca-1215\.env.ca-evidence")
RUNNER = ROOT / "tools" / "run_ca_blind_agent.py"
FREEZE_POINTER = ROOT / "data" / "ca-gt-frozen-current.json"
SPLIT_MANIFEST = ROOT / "data" / "ca-test-splits" / "frozen-v1" / "manifest.json"
BUDGETS = {
    "model_calls_per_case": 8,
    "model_tokens_per_case": 20000,
    "research_actions": 4,
    "research_plans": 2,
    "research_seconds": 30,
    "max_filings": 8,
    "max_docs": 12,
    "max_families": 11,
    "max_sec_requests": 35,
    "process_timeout": 240,
    "workers": 2,
}
CODE_FILES = [
    "tools/run_ca_blind_agent.py",
    "d2d/ca_runtime_reextract.py",
    "d2d/ca_profiles.py",
    "d2d/research_agent.py",
    "d2d/research_tools.py",
    "d2d/ca_blind_router.py",
    "d2d/ca_resolution.py",
    "d2d/ca_engine_benchmark.py",
    "d2d/ca_completeness.py",
    "d2d/ca_regular_cash_reextract.py",
    "d2d/ca_prediction_repair.py",
    "d2d/ca_rights_reextract.py",
    "d2d/ca_source_reextract.py",
    "d2d/ca_split_reextract.py",
    "d2d/ca_merger_reextract.py",
    "d2d/ca_followup_reextract.py",
    "d2d/sources/sec.py",
]


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def code_hashes() -> dict[str, str]:
    return {rel: sha256(ROOT / rel) for rel in CODE_FILES}


def frozen_gt():
    pointer = load(FREEZE_POINTER)
    gt = load(ROOT / pointer["announcement_gt"])
    return pointer["freeze_id"], gt


def regression_manifest() -> dict:
    freeze_id, gt = frozen_gt()
    split = load(SPLIT_MANIFEST)
    refs_by_id = {r["reference_id"]: r for r in gt["references"]}
    refs = [refs_by_id[rid] for rid in split["splits"]["regression"]["reference_ids"]]
    batch_manifest = {
        "schema_version": "ca-regression33-v1",
        "prepared_at": datetime.now(timezone.utc).isoformat(),
        "freeze_id": freeze_id,
        "split_manifest": str(SPLIT_MANIFEST.relative_to(ROOT)).replace("\\", "/"),
        "split": "regression",
        "rule": "The 27-event/33-announcement frozen regression split; one case per announcement reference.",
        "code_sha256": code_hashes(),
        "budgets": BUDGETS,
        "selections": [
            {
                "case": f"{i:02d}_{r['ticker']}_{r['announcement_date']}",
                "reference_id": r["reference_id"],
                "economic_event_id": r["economic_event_id"],
                "ticker": r["ticker"],
                "announcement_date": r["announcement_date"],
                "action_type": r["action_type"],
            }
            for i, r in enumerate(refs)
        ],
    }
    return batch_manifest, refs


def prepare(batch: str, run_name: str):
    run_dir = ROOT / "runs" / run_name
    if run_dir.exists() and any(run_dir.iterdir()):
        raise RuntimeError(f"Run directory already exists and is not empty: {run_dir}")
    if batch == "regression33":
        manifest, refs = regression_manifest()
        write(run_dir / "manifest.json", manifest)
        for i, ref in enumerate(refs):
            sel = manifest["selections"][i]
            write(run_dir / "g" / f"{sel['case']}.json", {"references": [ref]})
        jobs = load(ROOT / "data" / "ca-test-splits" / "frozen-v1" / "regression-runtime-jobs.json")
        write(run_dir / "runtime-jobs.json", jobs)
        return run_dir, manifest, [
            {"case": s["case"], "gt": run_dir / "g" / f"{s['case']}.json",
             "reference_id": s["reference_id"], "economic_event_id": s["economic_event_id"],
             "ticker": s["ticker"], "announcement_date": s["announcement_date"],
             "action_type": s["action_type"]}
            for s in manifest["selections"]
        ]
    if batch == "fresh18":
        source_dir = ROOT / "runs" / "r18v1"
        source_manifest = load(source_dir / "manifest.json")
        manifest = dict(source_manifest)
        manifest["schema_version"] = "ca-fresh-retest18-v1-rerun"
        manifest["prepared_at"] = datetime.now(timezone.utc).isoformat()
        manifest["source_selector_manifest"] = "runs/r18v1/manifest.json"
        manifest["source_selector_sha256"] = sha256(source_dir / "manifest.json")
        manifest["code_sha256"] = code_hashes()
        write(run_dir / "manifest.json", manifest)
        cases = []
        for i, sel in enumerate(manifest["selections"]):
            source_gt = source_dir / "g" / f"{i:02d}.json"
            ref = load(source_gt)["references"][0]
            if ref["reference_id"] != sel["reference_id"]:
                raise RuntimeError(f"GT/manifest mismatch at {source_gt}")
            gt_path = run_dir / "g" / f"{i:02d}.json"
            write(gt_path, {"references": [ref]})
            cases.append({
                "case": f"{i:02d}_{sel['ticker']}_{sel['announcement_date']}",
                "gt": gt_path, "reference_id": sel["reference_id"],
                "economic_event_id": sel["economic_event_id"],
                "ticker": sel["ticker"], "announcement_date": sel["announcement_date"],
                "action_type": sel["action_type"],
            })
        return run_dir, manifest, cases
    raise ValueError(batch)


def run_case(case: dict, run_dir: Path, timeout: int) -> dict:
    case_out = run_dir / "o" / case["case"]
    case_out.mkdir(parents=True, exist_ok=True)
    cmd = [
        PY, str(RUNNER),
        "--groundtruth", str(case["gt"]),
        "--out-dir", str(case_out),
        "--cache-dir", str(run_dir / "c"),
        "--model", "required",
        "--model-env", str(MODEL_ENV),
        "--max-model-calls", str(BUDGETS["model_calls_per_case"]),
        "--max-model-tokens", str(BUDGETS["model_tokens_per_case"]),
        "--max-research-actions", str(BUDGETS["research_actions"]),
        "--max-research-plans", str(BUDGETS["research_plans"]),
        "--max-research-seconds", str(BUDGETS["research_seconds"]),
        "--max-filings", str(BUDGETS["max_filings"]),
        "--max-docs", str(BUDGETS["max_docs"]),
        "--max-families", str(BUDGETS["max_families"]),
        "--max-sec-requests", str(BUDGETS["max_sec_requests"]),
    ]
    started = time.time()
    status = "FAILED"
    error = ""
    try:
        proc = subprocess.run(
            cmd, cwd=str(ROOT), capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=timeout,
        )
        (case_out / "process.log").write_text(
            (proc.stdout or "") + ("\n--- STDERR ---\n" + proc.stderr if proc.stderr else ""),
            encoding="utf-8",
        )
        if proc.returncode == 0:
            status = "COMPLETED"
        else:
            error = f"exit {proc.returncode}; {(proc.stderr or proc.stdout or '').strip()[-500:]}"
    except subprocess.TimeoutExpired as exc:
        status = "TIMEOUT"
        error = f"timeout after {timeout}s"
        (case_out / "process.log").write_text(
            ((exc.stdout or "") if isinstance(exc.stdout, str) else "") + "\n--- TIMEOUT ---\n",
            encoding="utf-8",
        )
    seconds = round(time.time() - started, 2)
    score = None
    usage = None
    evaluation_overall = None
    if (case_out / "evaluation.json").is_file():
        evaluation = load(case_out / "evaluation.json")
        evaluation_overall = evaluation.get("overall")
        score = (evaluation_overall or {}).get("completeness")
        usage = evaluation.get("usage")
    execution = {
        "case": case["case"],
        "reference_id": case["reference_id"],
        "economic_event_id": case.get("economic_event_id", case["reference_id"]),
        "ticker": case["ticker"],
        "announcement_date": case["announcement_date"],
        "action_type": case["action_type"],
        "status": status,
        "error": error,
        "seconds": seconds,
        "score": score,
        "usage": usage,
        "out": str(case_out),
    }
    write(case_out / "execution.json", execution)
    return execution


def summarize(run_dir: Path, manifest: dict, executions: list[dict], started: str, wall: float):
    counts = Counter()
    by_action = defaultdict(Counter)
    usage_total = Counter()
    rows = []
    for ex in executions:
        score = ex.get("score") or {}
        for k in ("A", "B", "C", "D"):
            n = int(score.get(k) or 0)
            counts[k] += n
            by_action[ex["action_type"]][k] += n
        if score:
            counts["evaluated"] += int(score.get("evaluated") or 0)
            counts["passed"] += int(score.get("passed") or 0)
            by_action[ex["action_type"]]["evaluated"] += int(score.get("evaluated") or 0)
            by_action[ex["action_type"]]["passed"] += int(score.get("passed") or 0)
        usage = ex.get("usage") or {}
        for key in ("calls", "input_tokens", "output_tokens"):
            if usage.get(key) is not None:
                usage_total[key] += int(usage[key])
        rows.append({k: ex.get(k) for k in (
            "case", "ticker", "announcement_date", "action_type", "reference_id",
            "economic_event_id", "status", "error", "seconds", "score", "usage", "out",
        )})
    evaluated = counts["evaluated"]
    score = dict(counts)
    score["accuracy"] = round(counts["passed"] / evaluated, 6) if evaluated else None
    summary = {
        "schema_version": "ca-retest-batch-summary-v1",
        "batch": manifest.get("schema_version"),
        "freeze_id": manifest.get("freeze_id"),
        "model": "deepseek-v4.1-flash",
        "model_env": str(MODEL_ENV),
        "started_at": started,
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "wall_seconds": round(wall, 2),
        "budgets": BUDGETS,
        "code_sha256": manifest.get("code_sha256"),
        "case_count": len(executions),
        "score": score,
        "by_action_type": {k: dict(v) for k, v in sorted(by_action.items())},
        "usage": dict(usage_total),
        "executions": rows,
    }
    write(run_dir / "batch-summary.json", summary)
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", choices=("regression33", "fresh18"), required=True)
    ap.add_argument("--run-name", required=True,
                    help="New directory name under runs/, e.g. r33v2")
    ap.add_argument("--timeout", type=int, default=BUDGETS["process_timeout"])
    args = ap.parse_args()
    run_dir, manifest, cases = prepare(args.batch, args.run_name)
    progress_path = run_dir / "progress.jsonl"
    started = datetime.now(timezone.utc).isoformat()
    t0 = time.time()
    done = 0
    executions = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=BUDGETS["workers"]) as pool:
        futures = {pool.submit(run_case, c, run_dir, args.timeout): c for c in cases}
        for fut in concurrent.futures.as_completed(futures):
            ex = fut.result()
            done += 1
            executions.append(ex)
            with progress_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(ex, ensure_ascii=False) + "\n")
            sc = ex.get("score") or {}
            print(f"[{done}/{len(cases)}] {ex['ticker']} {ex['announcement_date']} {ex['action_type']} "
                  f"{ex['status']} {ex['seconds']}s A={sc.get('A', '-')} B={sc.get('B', '-')} "
                  f"C={sc.get('C', '-')} D={sc.get('D', '-')}", flush=True)
    summary = summarize(run_dir, manifest, executions, started, time.time() - t0)
    print(json.dumps({k: summary[k] for k in ("batch", "case_count", "score", "usage", "wall_seconds")},
                     ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
