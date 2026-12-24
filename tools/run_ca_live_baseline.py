#!/usr/bin/env python3
"""Run a clean, no-postprocessing live baseline for the 229-reference CA benchmark.

The important difference from the published 219/229 snapshot is that this
runner starts from **task inputs only** (the 229 evaluation-unit IDs and their
reference-to-task mapping).  It never reads the old predictions or any
normalization/repair layer.  Each task goes through the normal blind runner in
its own subprocess; after all tasks finish, their outputs are merged and scored
once by the standard evaluator against the candidate GT.

The baseline protocol is deliberately explicit in `baseline-run.json` and in
the rendered manifest:
  - model calls: live (`--model required`), same per-case budgets as 229;
  - source cache: shared; used only for already-fetched public documents;
  - no offline re-extraction / evidence-recovery / rule-repair layers;
  - every case attempted once, no sample replacement or retry;
  - workers default 2, max 4 (SEC per-process throttle is not a global limiter).

Usage (dry run):
  python tools/run_ca_live_baseline.py --run-dir runs/ca-live-baseline-20261224 --dry-run

Usage (real run once a model credential is available):
  python tools/run_ca_live_baseline.py \
      --run-dir runs/ca-live-baseline-20261224 \
      --workers 4 --model required --model-env .env.ca-evidence
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SNAPSHOT = ROOT / "reports/ca-11-blind-snapshot"
GROUNDTRUTH = ROOT / "reports/ca-final-target-retest-20261223/groundtruth-229-candidate.json"
RUNNER = ROOT / "tools/run_ca_blind_agent.py"

DEFAULT_BUDGETS = {
    "model_calls_per_case": 8,
    "model_tokens_per_case": 60000,
    "research_actions": 4,
    "research_plans": 2,
    "research_seconds": 30,
    "max_filings": 8,
    "max_docs": 12,
    "max_families": 11,
    "max_sec_requests": 35,
    "process_timeout": 240,
}
CODE_FILES = [
    "tools/run_ca_blind_agent.py",
    "tools/publish_ca11_snapshot.py",
    "d2d/ca_blind_router.py",
    "d2d/ca_profiles.py",
    "d2d/research_agent.py",
    "d2d/research_tools.py",
    "d2d/ca_engine_benchmark.py",
    "d2d/ca_completeness.py",
    "d2d/ca_web_fallback.py",
]


def read_json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path: Path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _safe(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(value)).strip("_") or "case"


def _sha256(path: Path) -> str:
    import hashlib
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def build_plan(snapshot_dir: Path = SNAPSHOT, gt_path: Path = GROUNDTRUTH, limit: int = 0,
               task_ids: set[str] | None = None):
    """Create one task per evaluation-unit ID, using only GT + task mapping.

    It does NOT read the snapshot's predictions.  A task normally has one
    reference; if a future task groups several references, they are kept
    together.  The task ids are evaluation-unit identifiers from the existing
    snapshot manifest, not agent inputs.
    """
    snapshot_dir = Path(snapshot_dir)
    refs = read_json(gt_path).get("references") or []
    refs_by_id = {str(r["reference_id"]): r for r in refs}
    manifest = read_json(snapshot_dir / "manifest.json")
    mapping = {str(k): str(v) for k, v in (manifest.get("reference_task_ids") or {}).items()}

    missing = [rid for rid in refs_by_id if rid not in mapping]
    extra = [rid for rid in mapping if rid not in refs_by_id]
    if missing or extra:
        raise ValueError(f"task mapping mismatch: missing={len(missing)} extra={len(extra)}")

    by_task: dict[str, list[str]] = {}
    for rid, tid in mapping.items():
        by_task.setdefault(tid, []).append(rid)

    tasks = []
    for tid in sorted(by_task):
        rids = sorted(by_task[tid])
        task_refs = [refs_by_id[rid] for rid in rids]
        pairs = {(str(r.get("ticker") or "").upper(), str(r.get("announcement_date") or "")[:10]) for r in task_refs}
        if len(pairs) != 1:
            raise ValueError(f"task {tid} spans multiple ticker/date pairs: {sorted(pairs)}")
        ticker, ann = next(iter(pairs))
        tasks.append({
            "case": _safe(tid),
            "task_id": tid,
            "ticker": ticker,
            "announcement_date": ann,
            "reference_ids": rids,
            "references": task_refs,
        })
    if task_ids:
        tasks = [t for t in tasks if t["task_id"] in task_ids]
        unknown = sorted(set(task_ids) - {t["task_id"] for t in tasks})
        if unknown:
            raise ValueError(f"unknown --task-id: {unknown[:5]}")
    if limit and limit > 0:
        tasks = tasks[:limit]
    selected_ids = {rid for t in tasks for rid in t["reference_ids"]}
    selected_refs = [r for r in refs if str(r["reference_id"]) in selected_ids]
    selected_mapping = {rid: mapping[rid] for rid in selected_ids}
    return tasks, selected_refs, selected_mapping


def prepare(run_dir: Path, tasks, selected_refs, selected_mapping, gt_path: Path,
            all_ref_count: int | None = None, snapshot_dir: Path | None = None,
            resume: bool = False):
    run_dir = Path(run_dir)
    snapshot_dir = Path(snapshot_dir or SNAPSHOT)
    if resume and (run_dir / "task-manifest.json").is_file():
        manifest = read_json(run_dir / "task-manifest.json")
        kept = Path(str(manifest.get("evaluation_groundtruth") or ""))
        if not kept.is_absolute():
            kept = ROOT / kept
        if kept.is_file():
            return kept
        raise ValueError("resume: evaluation_groundtruth from task-manifest.json is missing")
    if run_dir.exists() and any(run_dir.iterdir()):
        raise RuntimeError(f"run directory already exists and is not empty: {run_dir}")
    run_dir.mkdir(parents=True, exist_ok=True)
    gt_out = run_dir / "g"
    gt_out.mkdir()
    for task in tasks:
        write_json(gt_out / f"{task['case']}.json", {"references": task["references"]})
    # A subset run evaluates against the matching subset; a full run evaluates
    # against the exact candidate GT file (byte-identical).
    full = all_ref_count is not None and len(selected_refs) == all_ref_count
    if full:
        eval_gt = Path(gt_path)
    else:
        eval_gt = run_dir / "groundtruth-subset.json"
        write_json(eval_gt, {"references": selected_refs})
    write_json(run_dir / "task-manifest.json", {
        "schema_version": "ca-live-baseline-task-manifest-v1",
        "task_source": str(snapshot_dir.relative_to(ROOT)).replace("\\", "/") if snapshot_dir.is_relative_to(ROOT) else str(snapshot_dir),
        "groundtruth": str(Path(gt_path).relative_to(ROOT)).replace("\\", "/") if Path(gt_path).is_relative_to(ROOT) else str(gt_path),
        "evaluation_groundtruth": str(eval_gt.relative_to(ROOT)).replace("\\", "/"),
        "reference_task_ids": selected_mapping,
        "task_count": len(tasks),
        "reference_count": len(selected_refs),
        "cases": [{
            "case": t["case"], "task_id": t["task_id"], "ticker": t["ticker"],
            "announcement_date": t["announcement_date"], "reference_ids": t["reference_ids"],
        } for t in tasks],
    })
    return eval_gt


def _child_cmd(task, run_dir: Path, args, gt_file: Path, case_dir: Path, cache_dir: Path):
    cmd = [
        sys.executable, str(RUNNER),
        "--groundtruth", str(gt_file),
        "--out-dir", str(case_dir),
        "--cache-dir", str(cache_dir),
        "--model", args.model,
        "--model-env", str(args.model_env),
        "--max-model-calls", str(args.budgets["model_calls_per_case"]),
        "--max-model-tokens", str(args.budgets["model_tokens_per_case"]),
        "--max-research-actions", str(args.budgets["research_actions"]),
        "--max-research-plans", str(args.budgets["research_plans"]),
        "--max-research-seconds", str(args.budgets["research_seconds"]),
        "--max-filings", str(args.budgets["max_filings"]),
        "--max-docs", str(args.budgets["max_docs"]),
        "--max-families", str(args.budgets["max_families"]),
        "--max-sec-requests", str(args.budgets["max_sec_requests"]),
    ]
    if getattr(args, "review_candidates", False):
        cmd.append("--review-candidates")
    if getattr(args, "step_critic", False):
        cmd.append("--step-critic")
    if getattr(args, "exchange_notices", False):
        cmd.append("--exchange-notices")
    if getattr(args, "web_search", False):
        cmd.append("--web-search")
    return cmd


def run_case(task, run_dir: Path, args, gt_file: Path, cache_dir: Path):
    case_dir = run_dir / "o" / task["case"]
    log_path = run_dir / "logs" / f"{task['case']}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    if args.resume and (case_dir / "predictions.jsonl").is_file() and (case_dir / "evaluation.json").is_file():
        return {"case": task["case"], "task_id": task["task_id"], "ticker": task["ticker"],
                "announcement_date": task["announcement_date"], "status": "RESUMED", "seconds": 0.0}
    case_dir.mkdir(parents=True, exist_ok=True)
    task_gt = run_dir / "g" / f"{task['case']}.json"
    if not task_gt.is_file():
        raise FileNotFoundError(f"missing per-case GT file: {task_gt}")
    cmd = _child_cmd(task, run_dir, args, task_gt, case_dir, cache_dir)
    t0 = time.monotonic()
    status, error = "FAILED", ""
    try:
        proc = subprocess.run(cmd, cwd=str(ROOT), text=True, encoding="utf-8", errors="replace",
                              capture_output=True, timeout=args.budgets["process_timeout"])
        log_path.write_text((proc.stdout or "") + ("\n--- STDERR ---\n" + (proc.stderr or "")), encoding="utf-8")
        status = "COMPLETED" if proc.returncode == 0 else "FAILED"
        if proc.returncode != 0:
            error = f"exit {proc.returncode}; {(proc.stderr or proc.stdout or '').strip()[-400:]}"
    except subprocess.TimeoutExpired as exc:
        status, error = "TIMEOUT", f"timeout after {args.budgets['process_timeout']}s"
        out = exc.stdout if isinstance(exc.stdout, str) else ""
        log_path.write_text(out + "\n--- TIMEOUT ---\n", encoding="utf-8")
    return {"case": task["case"], "task_id": task["task_id"], "ticker": task["ticker"],
            "announcement_date": task["announcement_date"], "status": status,
            "seconds": round(time.monotonic() - t0, 2), "error": error,
            "returncode": None if status == "TIMEOUT" else (0 if status == "COMPLETED" else 1)}


def _sum_usage(evals):
    total = {"calls": 0, "cached_calls": 0, "input_tokens": 0, "output_tokens": 0}
    by_op = {}
    model_config = None
    for e in evals:
        u = e.get("usage") or {}
        for k in total:
            total[k] += int(u.get(k) or 0)
        if model_config is None and e.get("model_config"):
            model_config = e["model_config"]
    return total, model_config


def assemble(run_dir: Path, tasks, args, gt_file: Path, execution):
    """Merge per-case outputs without applying any normalization/repair layer."""
    run_dir = Path(run_dir)
    by_case = {t["case"]: t for t in tasks}
    predictions = []
    progress = []
    eval_inputs = []
    missing_outputs = []
    seen_cases = set()
    for ex in execution:
        if ex["status"] not in ("COMPLETED", "RESUMED"):
            missing_outputs.append(ex["case"])
            continue
        case = ex["case"]
        task = by_case[case]
        seen_cases.add(case)
        case_dir = run_dir / "o" / case
        pred_file = case_dir / "predictions.jsonl"
        if not pred_file.is_file():
            missing_outputs.append(case)
            continue
        items = [json.loads(line) for line in pred_file.read_text(encoding="utf-8").splitlines() if line.strip()]
        if len(items) != 1:
            raise ValueError(f"case {case}: expected one blind task, got {len(items)} prediction rows")
        item = dict(items[0])
        item["task_id"] = task["task_id"]
        item["input"] = dict(item.get("input") or {})
        item["input"]["ticker"] = task["ticker"]
        item["input"]["announcement_date"] = task["announcement_date"]
        predictions.append(item)
        if (case_dir / "evaluation.json").is_file():
            eval_inputs.append(read_json(case_dir / "evaluation.json"))
        pg = case_dir / "progress.jsonl"
        if pg.is_file():
            rows = [json.loads(line) for line in pg.read_text(encoding="utf-8").splitlines() if line.strip()]
            if rows:
                row = dict(rows[-1])
                row["task_id"] = task["task_id"]
                row["index"] = len(progress) + 1
                row["total"] = len(tasks)
                progress.append(row)
    for task in tasks:
        if task["case"] not in seen_cases and task["case"] not in missing_outputs:
            missing_outputs.append(task["case"])

    usage, model_config = _sum_usage(eval_inputs)
    eval_path = run_dir / "evaluation.json"
    write_json(eval_path, {"overall": {}, "rows": [], "by_action_type": {},
                           "usage": usage, "model_config": model_config,
                           "provisional": True})
    # Build the manifest that publish_snapshot reads for reference_task_ids.
    mapping = {rid: t["task_id"] for t in tasks for rid in t["reference_ids"]}
    manifest = {
        "schema_version": "ca11-blind-snapshot-v1",
        "published_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "source_run_dir": str(run_dir.relative_to(ROOT)).replace("\\", "/") if run_dir.is_relative_to(ROOT) else str(run_dir),
        "groundtruth": str(gt_file.relative_to(ROOT)).replace("\\", "/") if gt_file.is_relative_to(ROOT) else str(gt_file),
        "task_count": len(tasks), "reference_count": sum(len(t["reference_ids"]) for t in tasks),
        "reference_task_ids": mapping,
        "model_config": model_config, "usage": usage,
    }
    write_json(run_dir / "manifest.json", manifest)
    pred_file = run_dir / "predictions.jsonl"
    pred_file.write_text("\n".join(json.dumps(p, ensure_ascii=False, default=str) for p in predictions) + ("\n" if predictions else ""), encoding="utf-8")
    (run_dir / "progress.jsonl").write_text("\n".join(json.dumps(p, ensure_ascii=False, default=str) for p in progress) + ("\n" if progress else ""), encoding="utf-8")

    from tools.publish_ca11_snapshot import publish_snapshot
    published = publish_snapshot(run_dir, run_dir, gt_file)
    # Add the no-postprocessing baseline protocol marker to the published manifest.
    baseline = {
        "schema_version": "ca-live-baseline-protocol-v1",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "no_offline_postprocessing": True,
        "note": "raw per-case blind-runner outputs merged; no residual/normalization/evidence-recovery layer applied",
        "tasks": len(tasks), "references": sum(len(t["reference_ids"]) for t in tasks),
        "workers": args.workers, "budgets": args.budgets, "model": args.model,
        "llm_planner": True, "review_candidates": bool(getattr(args, "review_candidates", False)),
        "step_critic": bool(getattr(args, "step_critic", False)),
        "exchange_notices": bool(getattr(args, "exchange_notices", False)),
        "web_search": bool(getattr(args, "web_search", False)),
        "execution": {"completed": sum(1 for e in execution if e["status"] in ("COMPLETED", "RESUMED")),
                      "failed": sum(1 for e in execution if e["status"] == "FAILED"),
                      "timeout": sum(1 for e in execution if e["status"] == "TIMEOUT"),
                      "missing_outputs": missing_outputs},
        "gt": str(gt_file.relative_to(ROOT)).replace("\\", "/") if gt_file.is_relative_to(ROOT) else str(gt_file),
    }
    published["baseline_protocol"] = baseline
    write_json(run_dir / "manifest.json", published)
    write_json(run_dir / "baseline-run.json", {"baseline_protocol": baseline, "executions": execution,
                                               "completed_at": datetime.now(timezone.utc).isoformat()})
    return published, baseline, missing_outputs


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run-dir", type=Path, default=ROOT / "runs/ca-live-baseline-20261224")
    ap.add_argument("--snapshot-dir", type=Path, default=SNAPSHOT)
    ap.add_argument("--groundtruth", type=Path, default=GROUNDTRUTH)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--model", choices=("auto", "required", "off"), default="required")
    ap.add_argument("--model-env", type=Path, default=ROOT / ".env.ca-evidence")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--task-id", action="append", default=[],
                    help="Run only the named evaluation-unit task(s); repeatable")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--review-candidates", action="store_true",
                    help="Enable the existing semantic candidate-review LLM pass")
    ap.add_argument("--step-critic", action="store_true",
                    help="Enable the existing per-step LLM critic pass")
    ap.add_argument("--exchange-notices", dest="exchange_notices", action="store_true",
                    default=True,
                    help="MIAX/OCC exchange-notice recovery (default ON, matching current live loop)")
    ap.add_argument("--no-exchange-notices", dest="exchange_notices", action="store_false",
                    help="Disable exchange-notice recovery for a controlled comparison")
    ap.add_argument("--web-search", dest="web_search", action="store_true", default=True,
                    help="OpenAI web-search fallback for empty captures (default ON; validated 2026-12-25)")
    ap.add_argument("--no-web-search", dest="web_search", action="store_false",
                    help="Disable web-search fallback for a controlled comparison")
    ap.add_argument("--skip-eval", action="store_true")
    ap.add_argument("--max-model-calls", type=int, default=DEFAULT_BUDGETS["model_calls_per_case"])
    ap.add_argument("--max-model-tokens", type=int, default=DEFAULT_BUDGETS["model_tokens_per_case"])
    ap.add_argument("--max-research-actions", type=int, default=DEFAULT_BUDGETS["research_actions"])
    ap.add_argument("--max-research-plans", type=int, default=DEFAULT_BUDGETS["research_plans"])
    ap.add_argument("--max-research-seconds", type=int, default=DEFAULT_BUDGETS["research_seconds"])
    ap.add_argument("--max-filings", type=int, default=DEFAULT_BUDGETS["max_filings"])
    ap.add_argument("--max-docs", type=int, default=DEFAULT_BUDGETS["max_docs"])
    ap.add_argument("--max-families", type=int, default=DEFAULT_BUDGETS["max_families"])
    ap.add_argument("--max-sec-requests", type=int, default=DEFAULT_BUDGETS["max_sec_requests"])
    ap.add_argument("--process-timeout", type=int, default=DEFAULT_BUDGETS["process_timeout"])
    args = ap.parse_args()
    if not 1 <= args.workers <= 4:
        ap.error("--workers must be 1..4 (the per-process SEC throttle is not a global limiter)")
    budgets = {k: getattr(args, k) for k in (
        "max_model_calls", "max_model_tokens", "max_research_actions", "max_research_plans",
        "max_research_seconds", "max_filings", "max_docs", "max_families", "max_sec_requests",
        "process_timeout")}
    budgets.update({
        "model_calls_per_case": budgets.pop("max_model_calls"),
        "model_tokens_per_case": budgets.pop("max_model_tokens"),
        "research_actions": budgets.pop("max_research_actions"),
        "research_plans": budgets.pop("max_research_plans"),
        "research_seconds": budgets.pop("max_research_seconds"),
    })
    args.budgets = budgets

    all_refs = read_json(args.groundtruth).get("references") or []
    tasks, selected_refs, selected_mapping = build_plan(
        args.snapshot_dir, args.groundtruth, args.limit, set(args.task_id) or None)
    run_dir = args.run_dir if args.run_dir.is_absolute() else (ROOT / args.run_dir)
    plan = {
        "run_dir": str(run_dir), "tasks": len(tasks), "references": len(selected_refs),
        "workers": args.workers, "model": args.model, "workers_max": 4,
        "review_candidates": bool(args.review_candidates), "step_critic": bool(args.step_critic),
        "exchange_notices": bool(args.exchange_notices),
        "web_search": bool(args.web_search),
        "budgets": budgets, "no_offline_postprocessing": True,
        "model_env_exists": Path(args.model_env).is_file(),
        "task_ids": [t["task_id"] for t in tasks],
    }
    if args.dry_run:
        print(json.dumps(plan, ensure_ascii=False, indent=1))
        return 0
    if not Path(args.model_env).is_file() and args.model != "off":
        raise SystemExit(f"model env file not found: {args.model_env}")
    # pypdf is intentionally vendored under the git-ignored docs/_pypdf path.
    # Without it, SEC 12(k) trading-suspension PDFs silently parse to empty
    # text and every TRADING_SUSPENSION case looks like an event miss.
    if any(r.get("action_type") == "TRADING_SUSPENSION" for r in selected_refs):
        sys.path.insert(0, str(ROOT / "docs" / "_pypdf"))
        try:
            import pypdf  # noqa: F401
        except ImportError:
            raise SystemExit("missing pypdf: install into docs/_pypdf (pip install --target docs/_pypdf pypdf) "
                             "before a baseline that includes TRADING_SUSPENSION")
    if args.model != "off" and not os.environ.get("CA_EVIDENCE_MODEL_API_KEY"):
        print("[live-baseline] note: model credentials are read from --model-env by each child runner", flush=True)
    gt_file = prepare(run_dir, tasks, selected_refs, selected_mapping, args.groundtruth,
                      all_ref_count=len(all_refs), snapshot_dir=args.snapshot_dir, resume=args.resume)
    cache_dir = run_dir / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    started = time.time()
    executions = []
    print(f"[live-baseline] start {len(tasks)} tasks, workers={args.workers}, model={args.model}, out={run_dir}", flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(run_case, t, run_dir, args, gt_file, cache_dir): t for t in tasks}
        for fut in concurrent.futures.as_completed(futures):
            try:
                ex = fut.result()
            except Exception as exc:
                t = futures[fut]
                ex = {"case": t["case"], "task_id": t["task_id"], "ticker": t["ticker"],
                      "announcement_date": t["announcement_date"], "status": "FAILED",
                      "seconds": 0.0, "error": f"{type(exc).__name__}: {exc}", "returncode": None}
            executions.append(ex)
            print(f"[{len(executions)}/{len(tasks)}] {ex.get('ticker')} {ex.get('announcement_date')} "
                  f"{ex['status']} {ex.get('seconds', 0)}s", flush=True)
    execution = sorted(executions, key=lambda e: e["task_id"])
    if args.skip_eval:
        print(json.dumps({"execution": execution, "wall_seconds": round(time.time() - started, 2)}, ensure_ascii=False))
        return 0
    try:
        published, baseline, missing = assemble(run_dir, tasks, args, gt_file, execution)
    except Exception as exc:
        print(f"[live-baseline] assemble failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise
    overall = published.get("overall", {})
    score = overall.get("completeness", {})
    baseline["wall_seconds"] = round(time.time() - started, 2)
    baseline["usage"] = published.get("usage", {})
    write_json(run_dir / "baseline-run.json", {"baseline_protocol": baseline, "executions": execution})
    print(json.dumps({
        "status": "DONE", "passed": score.get("passed"), "evaluated": score.get("evaluated"),
        "A": score.get("A"), "B": score.get("B"), "C": score.get("C"), "D": score.get("D"),
        "wall_seconds": baseline["wall_seconds"], "workers": args.workers,
        "completed": baseline["execution"]["completed"], "failed": baseline["execution"]["failed"],
        "timeout": baseline["execution"]["timeout"], "usage": published.get("usage"),
        "run_dir": str(run_dir),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
