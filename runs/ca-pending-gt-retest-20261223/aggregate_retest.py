#!/usr/bin/env python3
"""Aggregate the 15-case live retest without pretending it is the 229 batch."""
from __future__ import annotations

import csv
import hashlib
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/ca-pending-gt-retest-20261223"
CANDIDATE = ROOT / "data/ca-announcement-groundtruth-v3.5-pending-adjudicated-01.json"
DECISIONS = ROOT / "reports/ca-gt-pending-review-20261223/decisions.json"
OLD_RESULT = ROOT / "reports/ca-full229-retest-20261223/result.json"
OLD_EVAL = ROOT / "reports/ca-full229-retest-20261223/evaluation.json"
OLD_MANIFEST = ROOT / "reports/ca-full229-retest-20261223/manifest.json"
REPORT = ROOT / "reports/ca-pending-gt-retest-20261223"


def main():
    sys.path.insert(0, str(ROOT))
    from d2d.ca_engine_benchmark import evaluate_engine_dataset

    REPORT.mkdir(parents=True, exist_ok=True)
    candidate = json.loads(CANDIDATE.read_text(encoding="utf-8"))
    decisions = json.loads(DECISIONS.read_text(encoding="utf-8"))["decisions"]
    old_result = json.loads(OLD_RESULT.read_text(encoding="utf-8"))
    old_rows = {r["reference_id"]: r for r in old_result["rows"]}
    old_manifest = json.loads(OLD_MANIFEST.read_text(encoding="utf-8"))
    batch = json.loads((RUN / "batch-summary.json").read_text(encoding="utf-8"))
    status_by_ref = {s["reference_id"]: s for s in batch["statuses"]}
    by_id = {r["reference_id"]: r for r in candidate["references"]}
    refs = [by_id[rid] for rid in decisions]
    task_ids = []
    preds = {}
    usage = Counter()
    configs = []
    for rid in decisions:
        task_id = old_manifest["reference_task_ids"][rid]
        task_ids.append(task_id)
        out = RUN / task_id
        records = [json.loads(line) for line in (out / "predictions.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
        if len(records) != 1:
            raise ValueError(f"expected one prediction record for {rid}, got {len(records)}")
        preds[task_id] = records[0].get("predictions") or []
        e = json.loads((out / "evaluation.json").read_text(encoding="utf-8"))
        u = e.get("usage") or {}
        for key in ("calls", "input_tokens", "output_tokens", "cached_calls"):
            usage[key] += int(u.get(key) or 0)
        configs.append(e.get("model_config") or {})
    evaluation = evaluate_engine_dataset(refs, preds, task_ids=task_ids)

    def mismatch_fields(row):
        out = []
        for key, item in row["fields"].items():
            status = item.get("gt_status")
            if status == "UNRESOLVED":
                continue
            if status in {"NOT_DISCLOSED_AT_ANNOUNCEMENT", "NOT_APPLICABLE"}:
                # The expected state is absence; value_ok is None by design.
                if not item.get("status_ok"):
                    out.append(key)
                continue
            if not (item.get("value_ok") and item.get("status_ok")):
                out.append(key)
        return out

    rows = []
    for row in evaluation["rows"]:
        rid = row["reference_id"]
        old = old_rows[rid]
        unresolved = sorted(k for k, v in row["fields"].items() if v.get("gt_status") == "UNRESOLVED")
        rows.append({
            "reference_id": rid,
            "ticker": old["ticker"],
            "date": old["date"],
            "action_type": row["action_type"],
            "old_grade": old["group"],
            "new_grade": row["completeness_group"],
            "event_found": row["event_found"],
            "model_mismatches": mismatch_fields(row),
            "remaining_gt_unresolved": unresolved,
            "old_gt_pending": old.get("gt_pending") or [],
            "status": status_by_ref[rid]["status"],
        })
    grade_old = Counter(r["old_grade"] for r in rows)
    grade_new = Counter(r["new_grade"] for r in rows)
    c_only = [r for r in rows if r["old_grade"] == "C"]
    pending_old = sum(len(r["old_gt_pending"]) for r in rows if r["old_grade"] == "C")
    pending_new = sum(len(r["remaining_gt_unresolved"]) for r in c_only)
    result = {
        "kind": "TARGETED_GT_PENDING_LIVE_RETEST",
        "scope": 15,
        "scope_note": "13 C rows plus 2 A rows carrying gt_pending in the 229-case report; not a new full-229 batch",
        "old_grades": dict(grade_old),
        "new_grades": dict(grade_new),
        "converted_c_to_pass": sum(1 for r in rows if r["old_grade"] == "C" and r["new_grade"] in {"A", "B"}),
        "regressions": [r["reference_id"] for r in rows if r["old_grade"] in {"A", "B"} and r["new_grade"] == "C"],
        "c_pending_fields_before": pending_old,
        "c_pending_fields_after": pending_new,
        "c_cases_with_no_unresolved": sum(1 for r in c_only if not r["remaining_gt_unresolved"]),
        "result": {
            **{k: evaluation[k] for k in ("overall", "dual_metrics", "by_action_type", "schema_validation") if k in evaluation},
            "rows": evaluation["rows"],
            "usage": dict(usage),
            "model_config": configs[0] if configs else {},
        },
        "rows": rows,
        "batch_summary": batch,
        "not_published_to_webapp": True,
        "candidate_groundtruth": str(CANDIDATE.relative_to(ROOT)).replace("\\", "/"),
        "candidate_sha256": hashlib.sha256(CANDIDATE.read_bytes()).hexdigest(),
    }
    (REPORT / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with (REPORT / "cases.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["reference_id", "ticker", "date", "action_type", "old_grade", "new_grade",
                         "event_found", "model_mismatches", "remaining_gt_unresolved", "old_gt_pending", "status"])
        for r in rows:
            writer.writerow([
                r["reference_id"], r["ticker"], r["date"], r["action_type"], r["old_grade"], r["new_grade"],
                r["event_found"], ";".join(r["model_mismatches"]), ";".join(r["remaining_gt_unresolved"]),
                ";".join(r["old_gt_pending"]), r["status"],
            ])
    pred_path = REPORT / "predictions.jsonl"
    with pred_path.open("w", encoding="utf-8") as fh:
        for rid in decisions:
            task_id = old_manifest["reference_task_ids"][rid]
            rec = [json.loads(line) for line in (RUN / task_id / "predictions.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()][0]
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    (REPORT / "groundtruth-15.json").write_text(json.dumps({
        "schema_version": "ca-targeted-retest-groundtruth-v1",
        "references": refs,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    code = {}
    try:
        code["git_head"] = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        code["dirty"] = bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT, text=True).strip())
    except Exception:
        pass
    for name in ("tools/run_ca_blind_agent.py", "d2d/ca_runtime_reextract.py", "d2d/ca_rights_reextract.py",
                 "d2d/ca_blind_router.py", "d2d/ca_engine_benchmark.py", "d2d/ca_benchmark.py"):
        p = ROOT / name
        code[name] = hashlib.sha256(p.read_bytes()).hexdigest()
    manifest = {
        "kind": "TARGETED_GT_PENDING_LIVE_RETEST",
        "review_id": "ca-gt-pending-review-20261223",
        "report_dir": str(REPORT.relative_to(ROOT)).replace("\\", "/"),
        "candidate_groundtruth": str(CANDIDATE.relative_to(ROOT)).replace("\\", "/"),
        "candidate_sha256": result["candidate_sha256"],
        "old_report": "reports/ca-full229-retest-20261223",
        "new_run_dir": str(RUN.relative_to(ROOT)).replace("\\", "/"),
        "scope": 15,
        "statuses": batch["statuses"],
        "batch_summary": str((RUN / "batch-summary.json").relative_to(ROOT)).replace("\\", "/"),
        "wall_seconds": batch["wall_seconds"],
        "workers": batch["workers"],
        "per_case_budget": batch["per_case_budget"],
        "source_cache_started_empty": batch["source_cache_started_empty"],
        "code": code,
    }
    (REPORT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("old_grades", "new_grades", "converted_c_to_pass", "regressions",
                                            "c_pending_fields_before", "c_pending_fields_after",
                                            "c_cases_with_no_unresolved")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
