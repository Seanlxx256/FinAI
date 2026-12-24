#!/usr/bin/env python3
"""Publish a durable, compact 11-CA blind-run snapshot under reports/ca-11-blind-snapshot/.

Runs live under runs/ (gitignored, ~1 GB with HTTP caches). This tool extracts the
authoritative predictions, dual-metric evaluation, per-task timing/discovery metadata,
and summary into a self-contained ~1 MB snapshot so `webapp/build_data.py` and
`tools/refresh_webapp.py` stay 100% reproducible from Git alone.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from d2d.ca_engine_benchmark import evaluate_engine_dataset  # noqa: E402
from d2d.ca_engine_spec import ENGINE_REQUIRED_FIELDS  # noqa: E402
from d2d.ca_resolution import classify_currency_basis  # noqa: E402
from d2d.ca_prediction_repair import repair_prediction_evidence  # noqa: E402
from d2d.ca_benchmark import build_pair_tasks, load_references  # noqa: E402

DEFAULT_RUN_DIR = ROOT / "runs/ca-blind-full-v2.2-sameday"
DEFAULT_GT = ROOT / "data/ca-engine-groundtruth-v2.2-sameday.json"
DEFAULT_SNAPSHOT_DIR = ROOT / "reports/ca-11-blind-snapshot"


def build_review_queue(evaluation: dict, references_by_id: dict, reference_task_ids: dict,
                       predictions_by_task: dict) -> list[dict]:
    """Filter the offline search review queue.

    The search extraction/case-state machinery is intentionally unchanged.
    The human queue is the C completeness failures plus A/B rows whose
    prediction confidence is LOW. A/B rows with only semantic or signoff flags
    stay out of the human queue.
    """
    queue = []
    for row in evaluation.get("rows", []):
        rid = str(row.get("reference_id") or "")
        ref = references_by_id.get(rid) or {}
        tid = str(reference_task_ids.get(rid) or "")
        preds = predictions_by_task.get(tid) or []
        group = str(row.get("completeness_group") or "")
        levels = [str((p.get("confidence") or {}).get("level") or "").upper() for p in preds]
        low = "LOW" in levels
        if group != "C" and not low:
            continue
        reasons = []
        if group == "C":
            reasons.append("completeness_C")
        if low:
            reasons.append("low_confidence")
        pending = ref.get("pending_field_review") if isinstance(ref.get("pending_field_review"), dict) else None
        if pending:
            reasons.append("gt_pending_review")
        source = ref.get("source") if isinstance(ref.get("source"), dict) else {}
        queue.append({
            "reference_id": rid,
            "task_id": tid,
            "ticker": ref.get("ticker") or (preds[0].get("input", {}).get("ticker") if preds else None),
            "announcement_date": ref.get("announcement_date"),
            "completeness_group": group,
            "event_found": row.get("event_found"),
            "review_reasons": reasons,
            "gt_pending": bool(pending),
            "gt_pending_outcome": (pending or {}).get("outcome"),
            "case_states": sorted({str(p.get("case_state") or "") for p in preds if p.get("case_state")}),
            "confidence_levels": sorted({level for level in levels if level}),
            "source_url": source.get("url"),
            "priority": 1 if pending else 2 if low else 3,
        })
    queue.sort(key=lambda item: (item["priority"], item.get("ticker") or "", item.get("task_id") or ""))
    return queue


def _enrich_prediction_provenance(pred: dict) -> dict:
    """Backfill currency_basis / ex_date_basis / direct_evidence / confidence on older runs."""
    out = dict(pred)
    action = str(out.get("action_type") or "").upper()
    fields = dict(out.get("fields") or {})
    statuses = dict(out.get("field_status") or {})
    quotes = dict(out.get("quotes") or {})
    field_basis = dict(out.get("field_basis") or {})

    # Currency basis classification (never invents missing values; classifies existing ones)
    for ccy_key, amt_keys in (
        ("currency", ("currency", "amount_per_share", "distribution_amount", "buyback_price", "subscription_price", "authorization_amount")),
        ("cash_ccy", ("cash_ccy", "cash_term")),
        ("receiving_currency", ("receiving_currency", "receiving_security", "stock_term")),
    ):
        if fields.get(ccy_key) not in (None, "", [], {}) and ccy_key not in field_basis:
            ctx = " ".join(
                str(x) for k in amt_keys for x in (quotes.get(k), fields.get(k))
                if x not in (None, "", [], {})
            )
            _code, basis = classify_currency_basis(ctx)
            if not basis:
                basis = "context_derived"
            field_basis[ccy_key] = basis
            if basis != "explicit":
                statuses[ccy_key] = "DERIVED"

    # Ex-date basis classification
    if fields.get("ex_date") not in (None, "", [], {}) and "ex_date" not in field_basis:
        if statuses.get("ex_date") == "DERIVED":
            field_basis["ex_date"] = "t_plus_1_derived"
        elif action == "REGULAR_CASH_DIVIDEND" and not quotes.get("ex_date") and fields.get("ex_date") == fields.get("record_date"):
            field_basis["ex_date"] = "t_plus_1_derived"
            statuses["ex_date"] = "DERIVED"
        else:
            field_basis["ex_date"] = "explicit"

    required = ENGINE_REQUIRED_FIELDS.get(action, ())
    req_derived = sorted(k for k in required if statuses.get(k) == "DERIVED")
    req_missing = [k for k in required if statuses.get(k) == "NOT_DISCLOSED_AT_ANNOUNCEMENT"]
    req_present = [k for k in required if statuses.get(k) in {"PRESENT", "DERIVED"}]
    direct_evidence = len(req_derived) == 0
    evidence_authority = "direct_only" if direct_evidence else "includes_derived"
    case_state = str(out.get("case_state") or "")
    if not req_missing and case_state != "human_review_required":
        conf_level = "HIGH"
    elif req_present:
        conf_level = "MEDIUM"
    else:
        conf_level = "LOW"

    out["field_status"] = statuses
    out["field_basis"] = field_basis
    out["currency_basis"] = out.get("currency_basis") or field_basis.get("currency") or field_basis.get("cash_ccy") or field_basis.get("receiving_currency")
    out["ex_date_basis"] = out.get("ex_date_basis") or field_basis.get("ex_date")
    out["direct_evidence"] = direct_evidence
    out["evidence_authority"] = evidence_authority
    out["confidence"] = out.get("confidence") or {
        "level": conf_level,
        "direct_evidence": direct_evidence,
        "evidence_authority": evidence_authority,
        "derived_fields": req_derived,
    }
    return out


def publish_snapshot(run_dir: Path, snapshot_dir: Path = DEFAULT_SNAPSHOT_DIR,
                     gt_path: Path = DEFAULT_GT) -> dict:
    run_dir = Path(run_dir)
    snapshot_dir = Path(snapshot_dir)
    gt_path = Path(gt_path)

    pred_file = run_dir / "predictions.jsonl"
    eval_file = run_dir / "evaluation.json"
    if not pred_file.exists():
        raise FileNotFoundError(f"missing {pred_file}")

    raw_eval = json.loads(eval_file.read_text(encoding="utf-8")) if eval_file.exists() else {}
    usage = raw_eval.get("usage") or {}
    model_config = raw_eval.get("model_config") or {}
    run_manifest = {}
    if (run_dir / "manifest.json").exists():
        try:
            run_manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            run_manifest = {}
    reference_task_ids = run_manifest.get("reference_task_ids") or {}

    # Load and enrich predictions
    pred_rows = []
    predictions_by_task: dict[str, list[dict]] = {}
    for line in pred_file.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        enriched_preds = [_enrich_prediction_provenance(repair_prediction_evidence(p)) for p in (item.get("predictions") or [])]
        item["predictions"] = enriched_preds
        pred_rows.append(item)
        predictions_by_task[str(item["task_id"])] = enriched_preds

    # Collect per-task runtime metadata (discovery, router_mode, duration_s, case_states)
    task_meta: dict[str, dict] = {}
    progress_file = run_dir / "progress.jsonl"
    if progress_file.exists():
        for line in progress_file.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            tid = str(row.get("task_id") or "")
            if tid:
                task_meta[tid] = {
                    "ticker": row.get("ticker", ""),
                    "announcement_date": row.get("announcement_date", ""),
                    "discovery": row.get("discovery", ""),
                    "routed": row.get("routed") or [],
                    "router_mode": row.get("router_mode", ""),
                    "duration_s": row.get("duration_s", 0),
                    "case_states": row.get("case_states") or [],
                }
    # Fill any gaps from per-task checkpoints if present
    tasks_dir = run_dir / "tasks"
    if tasks_dir.exists():
        for item in pred_rows:
            tid = str(item["task_id"])
            if tid in task_meta:
                continue
            ckpt = tasks_dir / f"{tid}.json"
            if ckpt.exists():
                try:
                    c = json.loads(ckpt.read_text(encoding="utf-8"))
                    task_meta[tid] = {
                        "ticker": (c.get("input") or {}).get("ticker", ""),
                        "announcement_date": (c.get("input") or {}).get("announcement_date", ""),
                        "discovery": c.get("discovery", ""),
                        "routed": (c.get("routing") or {}).get("families") or [],
                        "router_mode": (c.get("routing") or {}).get("router_mode", ""),
                        "duration_s": c.get("duration_s", 0),
                        "case_states": [
                            f"{r.get('action_type')}:{r.get('case_state')}"
                            for r in (c.get("family_runs") or [])
                        ],
                    }
                except (OSError, ValueError):
                    pass

    # Re-evaluate against GT so dual_metrics (contract vs strict_explicit) are always populated
    refs = load_references(gt_path)
    refs_by_id = {str(r["reference_id"]): r for r in refs}
    tasks = build_pair_tasks(refs)
    # Match only tasks present in this run (handles both full 200-ref runs and smaller subsets)
    matched_refs = []
    matched_task_ids = []
    task_by_pair = {
        ((item.get("input") or {}).get("ticker", "").upper(), (item.get("input") or {}).get("announcement_date", "")): str(item["task_id"])
        for item in pred_rows
    }
    for task in tasks:
        tid = task_by_pair.get((task.ticker.upper(), task.announcement_date))
        if tid is None and task.task_id in predictions_by_task:
            tid = task.task_id
        if tid is None:
            tid = f"missing:{task.ticker}:{task.announcement_date}"
        for rid in task.reference_ids:
            matched_refs.append(refs_by_id[rid])
            mapped = str(reference_task_ids.get(rid) or "")
            matched_task_ids.append(mapped if mapped in predictions_by_task else tid)

    evaluation = evaluate_engine_dataset(matched_refs, predictions_by_task, task_ids=matched_task_ids)
    evaluation["usage"] = usage
    evaluation["model_config"] = model_config

    review_queue = build_review_queue(evaluation, refs_by_id, reference_task_ids, predictions_by_task)

    snapshot_dir.mkdir(parents=True, exist_ok=True)
    (snapshot_dir / "predictions.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False, default=str) for r in pred_rows) + "\n",
        encoding="utf-8",
    )
    (snapshot_dir / "evaluation.json").write_text(
        json.dumps(evaluation, ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8",
    )
    (snapshot_dir / "task-meta.json").write_text(
        json.dumps(task_meta, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (snapshot_dir / "review-queue.json").write_text(
        json.dumps({
            "schema_version": "ca11-search-review-queue-v1",
            "policy": "Human review queue = completeness C plus A/B predictions with confidence LOW. A/B semantic/signoff flags alone are not a human-queue item.",
            "count": len(review_queue),
            "completeness_c_count": sum(1 for item in review_queue if "completeness_C" in item["review_reasons"]),
            "low_confidence_count": sum(1 for item in review_queue if "low_confidence" in item["review_reasons"]),
            "gt_pending_count": sum(1 for item in review_queue if item["gt_pending"]),
            "items": review_queue,
        }, ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8",
    )
    summary_src = run_dir / "summary.md"
    from d2d.ca_completeness import render_completeness_markdown
    if summary_src.exists():
        summary_text = summary_src.read_text(encoding="utf-8")
        summary_text = re.sub(r"(?ms)^## Required 字段完整性（主评分）\n.*?(?=^## |\Z)", "", summary_text)
        summary_text += "\n\n" + render_completeness_markdown(evaluation) + "\n"
        (snapshot_dir / "summary.md").write_text(summary_text, encoding="utf-8")
    else:
        (snapshot_dir / "summary.md").write_text(render_completeness_markdown(evaluation) + "\n", encoding="utf-8")

    try:
        rel_gt = str(gt_path.resolve().relative_to(ROOT.resolve())).replace("\\", "/")
    except ValueError:
        rel_gt = str(gt_path)
    try:
        rel_run = str(run_dir.resolve().relative_to(ROOT.resolve())).replace("\\", "/")
    except ValueError:
        rel_run = str(run_dir)
    try:
        rel_snapshot = str(snapshot_dir.resolve().relative_to(ROOT.resolve())).replace("\\", "/")
    except ValueError:
        rel_snapshot = str(snapshot_dir)

    manifest = {
        "schema_version": "ca11-blind-snapshot-v1",
        "published_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "source_run_dir": rel_run,
        "groundtruth": rel_gt,
        "task_count": len(pred_rows),
        "reference_count": len(matched_refs),
        "reference_task_ids": reference_task_ids,
        "model_config": model_config,
        "usage": {
            "calls": usage.get("calls", 0),
            "cached_calls": usage.get("cached_calls", 0),
            "input_tokens": usage.get("input_tokens", 0),
            "output_tokens": usage.get("output_tokens", 0),
        },
        "overall": evaluation.get("overall"),
        "dual_metrics": evaluation.get("dual_metrics"),
        "review_queue": {
            "path": rel_snapshot + "/review-queue.json",
            "policy": "C completeness failures plus A/B confidence LOW; semantic/signoff flags alone are not a human queue.",
            "count": len(review_queue),
            "completeness_c_count": sum(1 for item in review_queue if "completeness_C" in item["review_reasons"]),
            "low_confidence_count": sum(1 for item in review_queue if "low_confidence" in item["review_reasons"]),
            "gt_pending_count": sum(1 for item in review_queue if item["gt_pending"]),
        },
    }
    (snapshot_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8",
    )
    return manifest


def main() -> None:
    ap = argparse.ArgumentParser(description="Publish durable 11-CA blind snapshot for webapp")
    ap.add_argument("--run-dir", type=Path, default=DEFAULT_RUN_DIR)
    ap.add_argument("--snapshot-dir", type=Path, default=DEFAULT_SNAPSHOT_DIR)
    ap.add_argument("--groundtruth", type=Path, default=DEFAULT_GT)
    args = ap.parse_args()
    manifest = publish_snapshot(args.run_dir, args.snapshot_dir, args.groundtruth)
    ov = manifest["overall"]
    dm = manifest["dual_metrics"]
    print(
        f"Published snapshot -> {args.snapshot_dir} | refs={manifest['reference_count']} "
        f"| recall={ov['event_found']}/{ov['events']} ({ov['event_recall']*100:.1f}%) "
        f"| contract={dm['contract']['value_hits']}/{dm['contract']['value_total']} ({(dm['contract']['value_accuracy'] or 0)*100:.1f}%) "
        f"| strict_explicit={dm['strict_explicit']['value_hits']}/{dm['strict_explicit']['value_total']} ({(dm['strict_explicit']['value_accuracy'] or 0)*100:.1f}%) "
        f"| status={ov['status_hits']}/{ov['status_total']} ({(ov['status_accuracy'] or 0)*100:.1f}%) "
        f"| fab={ov['fabricated_fields']}"
    )


if __name__ == "__main__":
    main()
