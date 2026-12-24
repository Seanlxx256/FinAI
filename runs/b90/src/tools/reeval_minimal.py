import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from d2d.ca_benchmark import build_tasks, evaluate_dataset, load_references  # noqa: E402


def run(run_dir):
    refs = load_references(ROOT / "data/ca-all-groundtruth-20261215.json")
    tasks = build_tasks(refs)
    rows = [json.loads(line) for line in (ROOT / run_dir / "progress.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    predictions = {row["task_id"]: row["predictions"] for row in rows}
    selected_refs = refs[:len(tasks)]
    ids = [task.task_id for task in tasks]
    result = evaluate_dataset(selected_refs, predictions, task_ids=ids)
    out = ROOT / run_dir / "evaluation_minimal.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# Minimal required-field evaluation",
        "",
        f"events: {result['overall']['events']}",
        f"event_found: {result['overall']['event_found']}/{result['overall']['events']}",
        f"fields: {result['overall']['fields_hit']}/{result['overall']['fields_total']}",
        f"field_scored_events: {result['overall']['field_scored_events']}",
        "",
        "| action_type | events | event_found | fields | scored_events |",
        "|---|---:|---:|---:|---:|",
    ]
    for action, stat in sorted(result["by_action_type"].items()):
        lines.append(f"| {action} | {stat['events']} | {stat['event_found']} | "
                     f"{stat['fields_hit']}/{stat['fields_total']} | {stat['field_scored_events']} |")
    (ROOT / run_dir / "summary_minimal.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(run_dir, result["overall"])


if __name__ == "__main__":
    run("runs/ca-all-20261215-llm")
    run("runs/ca-all-20261215-rules")
