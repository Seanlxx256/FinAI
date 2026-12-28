#!/usr/bin/env python3
"""Retry only tasks whose previous LLM call failed or returned an empty response."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import tools.run_other_ca as base  # noqa: E402
import tools.run_ca_benchmark as runner  # noqa: E402
from d2d.ca_benchmark import build_tasks, evaluate_dataset, load_references  # noqa: E402


def failed(row: dict) -> bool:
    calls = row.get("agent_calls") or []
    if not calls:
        return False
    for call in calls:
        usage = call.get("usage") or {}
        if usage.get("error") or not usage.get("response_text"):
            return True
    return False


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source-run", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()
    refs = load_references(ROOT / "data/ca-all-groundtruth-20261215.json")
    tasks = {task.task_id: task for task in build_tasks(refs)}
    old_rows = [json.loads(line) for line in
                (args.source_run / "progress.jsonl").read_text(encoding="utf-8").splitlines()
                if line.strip()]
    retry_ids = [row["task_id"] for row in old_rows if failed(row)]
    print(f"RETRY tasks={len(retry_ids)}", flush=True)
    cmap = base.cik_map()
    titles = base.title_map()
    by_id = {row["task_id"]: row for row in old_rows}
    for index, task_id in enumerate(retry_ids, 1):
        task = tasks[task_id]
        row = runner._run_task(task, cmap, titles, use_llm=True)
        by_id[task_id] = row
        print(f"[{index}/{len(retry_ids)}] {task_id} {task.ticker} "
              f"calls={[c.get('usage', {}).get('attempts', 0) for c in row.get('agent_calls', [])]}",
              flush=True)
        time.sleep(1)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    rows = [by_id[row["task_id"]] for row in old_rows]
    predictions = {row["task_id"]: row["predictions"] for row in rows}
    result = evaluate_dataset(refs, predictions, task_ids=[task.task_id for task in tasks.values()])
    (args.out_dir / "progress.jsonl").write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n", encoding="utf-8")
    (args.out_dir / "evaluation.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# CA Agent Run (LLM retry)",
        "",
        f"tasks: {len(rows)}",
        f"event_found: {result['overall']['event_found']}/{result['overall']['events']}",
        f"fields: {result['overall']['fields_hit']}/{result['overall']['fields_total']}",
        "",
        "| action_type | events | event_found | fields |",
        "|---|---:|---:|---:|",
    ]
    for action, stat in sorted(result["by_action_type"].items()):
        lines.append(f"| {action} | {stat['events']} | {stat['event_found']} | "
                     f"{stat['fields_hit']}/{stat['fields_total']} |")
    (args.out_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(result["overall"], ensure_ascii=False), flush=True)
    print("WROTE", args.out_dir, flush=True)


if __name__ == "__main__":
    main()
