#!/usr/bin/env python3
"""Shadow-score LLM-first agent runs with the existing engine evaluator.

The runtime never receives GT.  This evaluator loads ground truth afterwards
and compares the agent's validated events (or proposed events for escalated
runs) with the same M&A fields and scoring logic used by the clean baseline.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from d2d.ca_engine_benchmark import evaluate_engine_reference

DEFAULT_GT = ROOT / "reports/ca-final-target-retest-20261223/groundtruth-229-candidate.json"
DEFAULT_MANIFEST = ROOT / "runs/ca-live-baseline-mini-4w-20261225/task-manifest.json"
DEFAULT_MINI_EVAL = ROOT / "runs/ca-live-baseline-mini-4w-20261225/evaluation.json"
DEFAULT_SOL_EVAL = ROOT / "reports/ca-live-baseline-snapshot-20261225/evaluation.json"


def load_json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def events_to_predictions(events: list[dict]) -> list[dict]:
    predictions = []
    for event in events or []:
        fields = {}
        field_status = {}
        for name, claim in (event.get("fields") or {}).items():
            fields[name] = claim.get("value")
            field_status[name] = claim.get("status") or "UNRESOLVED"
        predictions.append({
            "action_type": event.get("action_type"),
            "fields": fields,
            "field_status": field_status,
            "summary": event.get("summary", ""),
        })
    return predictions


def eval_row(rows: list[dict], reference_id: str) -> dict | None:
    for row in rows or []:
        if row.get("reference_id") == reference_id:
            return row
    return None


def summarize_row(row: dict | None) -> dict:
    if not row:
        return {}
    return {
        "reported_in_eval": True,
        "completeness_group": row.get("completeness_group"),
        "event_found": row.get("event_found"),
        "value_hits": row.get("value_hits"),
        "value_total": row.get("value_total"),
        "value_accuracy": row.get("value_accuracy"),
        "status_hits": row.get("status_hits"),
        "status_total": row.get("status_total"),
        "status_accuracy": row.get("status_accuracy"),
        "fabricated_fields": row.get("fabricated_fields"),
        "mismatched_fields": {
            field: {
                "gt_status": detail.get("gt_status"),
                "gt_value": detail.get("gt_value"),
                "predicted_status": detail.get("predicted_status"),
                "predicted_value": detail.get("predicted_value"),
                "value_ok": detail.get("value_ok"),
                "status_ok": detail.get("status_ok"),
            }
            for field, detail in (row.get("fields") or {}).items()
            if detail.get("value_ok") is False or detail.get("status_ok") is False
        },
    }


def evaluate_run(report_path: Path, gt_refs: dict[str, dict], manifest: dict,
                 mini_rows: list[dict], sol_rows: list[dict]) -> dict:
    report = load_json(report_path)
    task = report.get("input") or {}
    ticker = str(task.get("ticker") or "").upper()
    date = str(task.get("announcement_date") or "")[:10]
    task_row = next(
        (case for case in manifest.get("cases", [])
         if str(case.get("ticker") or "").upper() == ticker
         and str(case.get("announcement_date") or "")[:10] == date),
        None,
    )
    reference_ids = list((task_row or {}).get("reference_ids") or [])
    if not reference_ids:
        reference_ids = [
            rid for rid, ref in gt_refs.items()
            if str(ref.get("ticker") or "").upper() == ticker
            and str(ref.get("announcement_date") or "")[:10] == date
        ]
    events = report.get("events") if report.get("status") == "REVIEW_REQUIRED" else report.get("proposed_events") or report.get("events") or []
    predictions = events_to_predictions(events)
    event_types = {e.get("action_type") for e in events if e.get("action_type")}
    evaluation_rows = []
    for reference_id in reference_ids:
        ref = gt_refs.get(reference_id)
        if not ref:
            continue
        # Evaluate every GT reference in the task.  A reference whose action
        # type the agent did not report is a miss (event_found=false -> C), not
        # something to drop from the shadow comparison.
        result = evaluate_engine_reference(ref, predictions)
        row = {
            "reference_id": reference_id,
            "ticker": ref.get("ticker"),
            "announcement_date": ref.get("announcement_date"),
            "action_type": ref.get("action_type"),
            "action_type_reported": ref.get("action_type") in event_types,
            "predicted_action_types": sorted(event_types),
            "agent_status": report.get("status"),
            "stop_reason": report.get("stop_reason"),
            "guardrail_ok": (report.get("guardrail") or {}).get("ok"),
            "guardrail_errors": [
                {"code": e.get("code"), "field": e.get("field"), "message": e.get("message")}
                for e in ((report.get("guardrail") or {}).get("errors") or [])
            ],
            "guardrail_warnings": [
                {"code": w.get("code"), "field": w.get("field")}
                for w in ((report.get("guardrail") or {}).get("warnings") or [])
            ],
            "tools_used": report.get("research", {}).get("tools_used") or [],
            "steps": report.get("research", {}).get("steps"),
            "model_calls": report.get("research", {}).get("model_calls"),
            "tool_calls": report.get("research", {}).get("tool_calls"),
            "usage": report.get("usage") or {},
            "evaluated_events_source": "validated_events" if report.get("status") == "REVIEW_REQUIRED" else "proposed_events",
            "agent": {
                "completeness_group": result.get("completeness_group"),
                "event_found": result.get("event_found"),
                "value_hits": result.get("value_hits"),
                "value_total": result.get("value_total"),
                "value_accuracy": result.get("value_accuracy"),
                "status_hits": result.get("status_hits"),
                "status_total": result.get("status_total"),
                "status_accuracy": result.get("status_accuracy"),
                "fabricated_fields": result.get("fabricated_fields"),
                "mismatched_fields": {
                    field: {
                        "gt_status": d.get("gt_status"),
                        "gt_value": d.get("gt_value"),
                        "predicted_status": d.get("predicted_status"),
                        "predicted_value": d.get("predicted_value"),
                        "value_ok": d.get("value_ok"),
                        "status_ok": d.get("status_ok"),
                    }
                    for field, d in (result.get("fields") or {}).items()
                    if d.get("value_ok") is False or d.get("status_ok") is False
                },
            },
            "baseline_mini": summarize_row(eval_row(mini_rows, reference_id)),
            "baseline_sol": summarize_row(eval_row(sol_rows, reference_id)),
        }
        evaluation_rows.append(row)
    return {
        "run": str(report_path.parent),
        "report": str(report_path),
        "input": {"ticker": ticker, "announcement_date": date},
        "status": report.get("status"),
        "stop_reason": report.get("stop_reason"),
        "envelope": report.get("envelope") or {},
        "rows": evaluation_rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", nargs="+", required=True, help="run dirs or report.json paths")
    parser.add_argument("--gt", default=str(DEFAULT_GT))
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    parser.add_argument("--mini-eval", default=str(DEFAULT_MINI_EVAL))
    parser.add_argument("--sol-eval", default=str(DEFAULT_SOL_EVAL))
    parser.add_argument("--out-json", default="")
    parser.add_argument("--out-md", default="")
    args = parser.parse_args()

    gt = load_json(Path(args.gt))
    gt_refs = {ref.get("reference_id"): ref for ref in gt.get("references") or []}
    manifest = load_json(Path(args.manifest))
    mini_rows = load_json(Path(args.mini_eval)).get("rows", [])
    sol_rows = load_json(Path(args.sol_eval)).get("rows", [])
    results = []
    for raw in args.runs:
        path = Path(raw)
        report_path = path / "report.json" if path.is_dir() else path
        if not report_path.is_file():
            print(f"[skip] no report: {report_path}", file=sys.stderr)
            continue
        results.append(evaluate_run(report_path, gt_refs, manifest, mini_rows, sol_rows))

    if args.out_json:
        out = Path(args.out_json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({"runs": results}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = ["# LLM-first agent pilot — engine-evaluator shadow comparison", ""]
    lines.append("Shadow scoring only; GT is loaded after the run and is never passed to the agent. Results are small-n and illustrative, not a new benchmark baseline.")
    lines.append("")
    for run in results:
        lines.append(f"## {run['input']['ticker']} {run['input']['announcement_date']} — {run['status']} / {run['stop_reason']}")
        for row in run["rows"]:
            lines.append(f"- GT: {row['reference_id']} ({row['action_type']})")
            lines.append(f"- Agent: group={row['agent']['completeness_group']}, value={row['agent']['value_hits']}/{row['agent']['value_total']}, status={row['agent']['status_hits']}/{row['agent']['status_total']}, fabricated={row['agent']['fabricated_fields']}")
            if row["agent"]["mismatched_fields"]:
                for field, detail in row["agent"]["mismatched_fields"].items():
                    lines.append(f"  - mismatch `{field}`: GT={detail['gt_status']} {detail['gt_value']!r} vs agent={detail['predicted_status']} {detail['predicted_value']!r}")
            bm = row.get("baseline_mini") or {}
            bs = row.get("baseline_sol") or {}
            lines.append(f"- Baseline mini: group={bm.get('completeness_group')} value={bm.get('value_hits')}/{bm.get('value_total')} status={bm.get('status_hits')}/{bm.get('status_total')}; sol: group={bs.get('completeness_group')} value={bs.get('value_hits')}/{bs.get('value_total')} status={bs.get('status_hits')}/{bs.get('status_total')}")
            lines.append(f"- Guardrail: ok={row['guardrail_ok']}, errors={[e['code'] for e in row['guardrail_errors']]}, warnings={[w['code'] for w in row['guardrail_warnings']]}; tools={row['tools_used']}")
        lines.append("")
    if args.out_md:
        out = Path(args.out_md)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    # compact console summary
    for run in results:
        for row in run["rows"]:
            bm = row.get("baseline_mini") or {}
            print(f"{run['input']['ticker']:5} {run['input']['announcement_date']} agent={row['agent']['completeness_group']} "
                  f"value={row['agent']['value_hits']}/{row['agent']['value_total']} "
                  f"status={row['agent']['status_hits']}/{row['agent']['status_total']} "
                  f"fabricated={row['agent']['fabricated_fields']} "
                  f"mini_baseline={bm.get('completeness_group')} sol_baseline={(row.get('baseline_sol') or {}).get('completeness_group')} "
                  f"guardrail={row['guardrail_ok']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
