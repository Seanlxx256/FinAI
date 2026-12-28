import json
import shutil
import tempfile
from pathlib import Path
import unittest

from d2d.ca_completeness import classify_completeness, summarize_completeness
from d2d.ca_benchmark import build_pair_tasks, load_references
from d2d.ca_engine_benchmark import evaluate_engine_dataset


class CompletenessTest(unittest.TestCase):
    def row(self, status="PRESENT", **updates):
        row = dict(event_found=True, fields={"term": {"gt_status": status}},
                   value_hits=1, value_total=1, status_hits=1, status_total=1,
                   fabricated_fields=0, schema_issues=[])
        row.update(updates)
        return row

    def test_applicable_values_complete(self):
        self.assertEqual(classify_completeness(self.row()), "A")
        row = self.row()
        row["fields"]["other"] = {"gt_status": "NOT_APPLICABLE"}
        self.assertEqual(classify_completeness(row), "A")

    def test_undisclosed_and_extra_fabrication_are_separate(self):
        row = self.row()
        row["fields"]["other"] = {"gt_status": "NOT_DISCLOSED_AT_ANNOUNCEMENT"}
        row.update(fabricated_fields=1, status_total=2)
        score = summarize_completeness([row])
        self.assertEqual(score["B"], 1)
        self.assertEqual(score["accuracy"], 1)
        self.assertEqual(score["value_and_status_passed"], 0)
        self.assertEqual(score["complete_with_status_issues"], 1)

    def test_missed_wrong_unknown_and_invalid_do_not_pass(self):
        for change in (dict(event_found=False), dict(value_hits=0),
                       dict(value_hits=0, value_total=0), dict(schema_issues=["missing_gt"])):
            self.assertEqual(classify_completeness(self.row(**change)), "C")

    def test_zero_engine_fields_excluded_and_zero_denominator_is_null(self):
        score = summarize_completeness([self.row(fields={}, value_total=0)])
        self.assertEqual(score["D"], 1)
        self.assertEqual(score["evaluated"], 0)
        self.assertIsNone(score["accuracy"])

    def test_active_229_references_match_agreed_baseline(self):
        root = Path(__file__).resolve().parents[1]
        snapshot = root / "reports/ca-11-blind-snapshot"
        refs = load_references(root / "reports/ca-final-target-retest-20261223/groundtruth-229-candidate.json")
        records = [json.loads(line) for line in
                   (snapshot / "predictions.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
        manifest = json.loads((snapshot / "manifest.json").read_text(encoding="utf-8"))
        reference_task_ids = manifest.get("reference_task_ids") or {}
        by_pair = {(r["input"]["ticker"], r["input"]["announcement_date"]): r["task_id"] for r in records}
        predictions_by_task = {r["task_id"]: r["predictions"] for r in records}
        reference_map = {r["reference_id"]: r for r in refs}
        aligned, task_ids = [], []
        for task in build_pair_tasks(refs):
            pair_tid = by_pair.get((task.ticker, task.announcement_date))
            if pair_tid is None and task.task_id in predictions_by_task:
                pair_tid = task.task_id
            for rid in task.reference_ids:
                aligned.append(reference_map[rid])
                mapped = str(reference_task_ids.get(rid) or "")
                task_ids.append(mapped if mapped in predictions_by_task else (pair_tid or f"missing:{task.ticker}:{task.announcement_date}"))
        result = evaluate_engine_dataset(aligned, predictions_by_task, task_ids=task_ids)
        score = result["overall"]["completeness"]
        # 2026-12-23 229-reference candidate snapshot: original live baseline
        # 176/229, deterministic C repairs 199/229, eight targeted live retests
        # 207/229, then 12 source-backed residual repairs on 2026-12-24 -> 219.
        # The GT is still a review candidate (not frozen).
        self.assertEqual([score[k] for k in ("A", "B", "C", "D")], [131, 88, 10, 0])
        self.assertEqual((score["passed"], score["evaluated"]), (219, 229))
        self.assertAlmostEqual(score["accuracy"], 219 / 229)
        self.assertEqual(score["value_and_status_passed"], 204)
        self.assertEqual(score["complete_with_status_issues"], 15)
        self.assertEqual((score["event_missing"], score["event_found_fields_incomplete"]), (3, 7))
        for key in ("A", "B", "C", "D", "passed", "evaluated"):
            self.assertEqual(sum(b["completeness"][key] for b in result["by_action_type"].values()), score[key])
        self.assertEqual((result["overall"]["value_hits"], result["overall"]["value_total"]), (735, 746))
        self.assertEqual(result["overall"]["fabricated_fields"], 11)
        self.assertEqual(result["overall"]["status_hits"], 945)
        self.assertEqual(result["overall"]["strict_explicit_value_hits"], 583)
        self.assertEqual(result["overall"]["event_found"], 226)

    def test_snapshot_publish_keeps_missing_task_in_denominator_and_refreshes_summary(self):
        from tools.publish_ca11_snapshot import publish_snapshot
        root = Path(__file__).resolve().parents[1]
        snapshot = root / "reports/ca-11-blind-snapshot"
        gt = root / "reports/ca-final-target-retest-20261223/groundtruth-229-candidate.json"
        with tempfile.TemporaryDirectory() as temp:
            run_dir = Path(temp) / "run"
            run_dir.mkdir()
            for name in ("evaluation.json", "summary.md", "manifest.json", "task-meta.json"):
                shutil.copyfile(snapshot / name, run_dir / name)
            records = (snapshot / "predictions.jsonl").read_text(encoding="utf-8").splitlines()
            (run_dir / "predictions.jsonl").write_text("\n".join(records[1:]) + "\n", encoding="utf-8")
            dest = Path(temp) / "published"
            manifest = publish_snapshot(run_dir, dest, gt)
            score = manifest["overall"]["completeness"]
            self.assertEqual((score["evaluated"], score["D"]), (229, 0))
            self.assertEqual((score["passed"], score["event_missing"]), (218, 4))
            text = (dest / "summary.md").read_text(encoding="utf-8")
            self.assertEqual(text.count("## Required 字段完整性（主评分）"), 1)
            self.assertIn("218/229", text)


if __name__ == "__main__":
    unittest.main()
