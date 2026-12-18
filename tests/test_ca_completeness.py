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

    def test_archived_200_references_match_agreed_baseline(self):
        root = Path(__file__).resolve().parents[1]
        refs = load_references(root / "data/ca-engine-groundtruth-v2.2-sameday.json")
        records = [json.loads(line) for line in
                   (root / "reports/ca-11-blind-snapshot/predictions.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
        by_pair = {(r["input"]["ticker"], r["input"]["announcement_date"]): r["task_id"] for r in records}
        reference_map = {r["reference_id"]: r for r in refs}
        aligned, task_ids = [], []
        for task in build_pair_tasks(refs):
            for rid in task.reference_ids:
                aligned.append(reference_map[rid])
                task_ids.append(by_pair[(task.ticker, task.announcement_date)])
        result = evaluate_engine_dataset(aligned, {r["task_id"]: r["predictions"] for r in records}, task_ids=task_ids)
        score = result["overall"]["completeness"]
        # 2026-12-18 deterministic baseline (no new model calls):
        # M&A evidence repair + ratio/approx equivalence (5 rows), Rights Issue
        # source re-extraction (10 rows), conservative non-Rights source
        # re-extraction (9 rows), stock-split ex_date/ratio re-extraction
        # (12 rows, 11 C->A/B), regular-cash recovery (5 missed events + INTC/NEE
        # + DIS second installment, 8 rows), and M&A source re-extraction (8 rows)
        # and follow-up evidence (special ex-dates, LARK, SITC spin-off: 5 rows)
        # moved 56 C rows to A/B; the last 3 C are documented source/GT conflicts.
        self.assertEqual([score[k] for k in ("A", "B", "C", "D")], [108, 69, 3, 20])
        self.assertEqual((score["passed"], score["evaluated"]), (177, 180))
        self.assertAlmostEqual(score["accuracy"], 177 / 180)
        self.assertEqual(score["value_and_status_passed"], 169)
        self.assertEqual(score["complete_with_status_issues"], 8)
        self.assertEqual((score["event_missing"], score["event_found_fields_incomplete"]), (1, 2))
        for key in ("A", "B", "C", "D", "passed", "evaluated"):
            self.assertEqual(sum(b["completeness"][key] for b in result["by_action_type"].values()), score[key])
        self.assertEqual((result["overall"]["value_hits"], result["overall"]["fabricated_fields"]), (627, 5))
        self.assertEqual(result["overall"]["status_hits"], 803)
        self.assertEqual(result["overall"]["strict_explicit_value_hits"], 576)
        self.assertEqual(result["overall"]["event_found"], 199)
        rights = result["by_action_type"]["RIGHTS_ISSUE"]["completeness"]
        self.assertEqual([rights[k] for k in ("A", "B", "C", "D")], [1, 9, 1, 0])
        split = result["by_action_type"]["STOCK_SPLIT_REVERSE"]["completeness"]
        self.assertEqual([split[k] for k in ("A", "B", "C", "D")], [19, 0, 1, 0])
        cash = result["by_action_type"]["REGULAR_CASH_DIVIDEND"]["completeness"]
        self.assertEqual([cash[k] for k in ("A", "B", "C", "D")], [41, 0, 0, 0])
        ma = result["by_action_type"]["MERGER_AND_ACQUISITION"]["completeness"]
        self.assertEqual([ma[k] for k in ("A", "B", "C", "D")], [17, 5, 0, 0])
        sp = result["by_action_type"]["DEMERGER_OR_SPIN_OFF"]["completeness"]
        self.assertEqual([sp[k] for k in ("A", "B", "C", "D")], [1, 10, 0, 0])
        sc = result["by_action_type"]["SPECIAL_CASH_DIVIDEND"]["completeness"]
        self.assertEqual([sc[k] for k in ("A", "B", "C", "D")], [7, 13, 0, 0])
        self.assertEqual(result["by_action_type"]["BUYBACK_OR_TENDER"]["completeness"]["accuracy"], 1.0)

    def test_snapshot_publish_keeps_missing_task_in_denominator_and_refreshes_summary(self):
        from tools.publish_ca11_snapshot import publish_snapshot
        root = Path(__file__).resolve().parents[1]
        snapshot = root / "reports/ca-11-blind-snapshot"
        with tempfile.TemporaryDirectory() as temp:
            run_dir = Path(temp) / "run"
            run_dir.mkdir()
            for name in ("evaluation.json", "summary.md"):
                shutil.copyfile(snapshot / name, run_dir / name)
            records = (snapshot / "predictions.jsonl").read_text(encoding="utf-8").splitlines()
            (run_dir / "predictions.jsonl").write_text("\n".join(records[1:]) + "\n", encoding="utf-8")
            dest = Path(temp) / "published"
            manifest = publish_snapshot(run_dir, dest, root / "data/ca-engine-groundtruth-v2.2-sameday.json")
            score = manifest["overall"]["completeness"]
            self.assertEqual((score["evaluated"], score["D"]), (180, 20))
            self.assertEqual((score["passed"], score["event_missing"]), (176, 2))
            text = (dest / "summary.md").read_text(encoding="utf-8")
            self.assertEqual(text.count("## Required 字段完整性（主评分）"), 1)
            self.assertIn("176/180", text)


if __name__ == "__main__":
    unittest.main()
