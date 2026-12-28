import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from tools.supplement_ca_gt74 import build, validate_decision
from d2d.hashing import sha256_text_matches

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


class GT74SupplementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = ROOT / "data/ca-announcement-groundtruth-v3-review.json"
        cls.old = read(cls.base)
        cls.gt = read(ROOT / "data/ca-announcement-groundtruth-v3.1-followup-02.json")
        cls.refs = {r["reference_id"]: r for r in cls.gt["references"]}
        cls.report = read(ROOT / "reports/ca-gt74/review-02.json")
        cls.targets = read(ROOT / "data/ca-gt74/targets.json")["targets"]
        cls.decisions = read(ROOT / "data/ca-gt74/decisions-followup-02.json")["decisions"]

    def test_baseline_hash_and_unrelated_roots_unchanged(self):
        self.assertTrue(sha256_text_matches(self.base, self.gt["parent_gt_sha256"]))
        target_ids = {t["reference_id"] for t in self.targets}
        for old in self.old["references"]:
            if old.get("root_reference_id", old["reference_id"]) not in target_ids:
                self.assertEqual(old, self.refs[old["reference_id"]])
        lifecycle = read(ROOT / "data/ca-lifecycle-groundtruth-v1.1-followup-02.json")
        parent = ROOT / lifecycle["parent_gt"]
        parent_events = read(parent)["events"]
        self.assertTrue(sha256_text_matches(parent, lifecycle["parent_gt_sha256"]))
        self.assertEqual(lifecycle["events"][:len(parent_events)], parent_events)

    def test_74_roots_partition_without_claiming_new_score(self):
        report = self.report
        self.assertEqual(len({r["root_reference_id"] for r in report["rows"]}), 74)
        self.assertEqual(sum(report["counts"].values()), 74)
        self.assertEqual(report["counts"]["OPEN_REVIEW"], 47)
        self.assertEqual(report["counts"]["RESOLVED_ORIGINAL_GAPS"], 25)
        self.assertIsNone(report["agent_accuracy"])
        self.assertEqual(report["agent_rerun_status"], "NOT_RUN_ON_THIS_GT_VERSION")

    def test_later_exdates_are_separate_nodes_and_preserve_anchor_answers(self):
        for rid, date in [("CA-special-cash-06", "2025-09-18"), ("CA-special-cash-13", "2026-11-11"),
                          ("CA-special-cash-18", "2024-03-13"), ("CA-special-cash-19", "2024-08-02"),
                          ("CA-special-cash-20", "2025-12-17"), ("CA-stock-dividend-18", "2024-02-12")]:
            initial = self.refs[rid]
            later = self.refs[rid + "-review02-" + date.replace("-", "")]
            self.assertIsNone(initial["same_day_fields"]["ex_date"]["value"])
            self.assertEqual(later["economic_event_id"], initial["economic_event_id"])
            self.assertEqual(later["gt_node_role"], "FOLLOWUP_REQUIRED_COMPLETE")
            for item in later["same_day_fields"].values():
                self.assertLessEqual(item["source_date"], date)
            self.assertEqual({i["source_date"] for i in later["same_day_fields"].values()}, {date})

    def test_same_day_notices_correct_anchor_without_extra_node(self):
        for rid, expected in [("CA-special-cash-08", "2025-09-02"), ("CA-special-cash-17", "2024-04-02")]:
            self.assertEqual(self.refs[rid]["same_day_fields"]["ex_date"]["value"], expected)
            self.assertFalse(any(r["reference_id"].startswith(rid + "-review02-") for r in self.gt["references"]))

    def test_different_programs_elections_and_cancellations_not_merged(self):
        for rid in ("CA-buyback_or_tender-04", "CA-buyback_or_tender-19"):
            self.assertEqual(self.refs[rid]["same_day_fields"]["buyback_price"]["status"], "NOT_APPLICABLE")
        for rid in ("CA-buyback_or_tender-01", "CA-buyback_or_tender-16", "CA-buyback_or_tender-20"):
            self.assertNotEqual(self.refs[rid]["same_day_fields"]["buyback_price"]["status"], "NOT_APPLICABLE")
        for rid in ("CA-rights-06", "CA-rights-07"):
            node = next(r for r in self.gt["references"] if r["reference_id"].startswith(rid + "-review02-"))
            self.assertEqual(node["gt_node_role"], "FOLLOWUP_TERMINATED_NOT_COMPLETE")
            self.assertNotEqual(node["review_status"], "source_reviewed")
        tcbx = self.refs["CA-merger-06-review02-20260202"]
        self.assertEqual(tcbx["same_day_fields"]["cash_term"]["status"], "UNRESOLVED")
        self.assertEqual(tcbx["auxiliary_observations"]["cash_election"]["stock"], "0.13540")

    def test_sec_filing_dates_not_transaction_or_period_dates(self):
        rmbs = self.refs["CA-buyback_or_tender-20-review02-20240502"]
        self.assertEqual(rmbs["same_day_fields"]["buyback_price"]["value"], "62.09")
        self.assertEqual(rmbs["announcement_date"], "2024-05-02")
        self.assertEqual(rmbs["same_day_fields"]["buyback_ratio"]["status"], "UNRESOLVED")
        prg = self.refs["CA-buyback_or_tender-01-review02-20261102"]
        self.assertEqual(prg["auxiliary_observations"]["expected_settlement"], "Q1 2027")

    def test_temporal_and_source_guard_reject_bad_decisions(self):
        decision = copy.deepcopy(self.decisions[0])
        target = next(t for t in self.targets if t["reference_id"] == decision["reference_id"])
        decision["source_date"] = "2027-01-01"
        with self.assertRaises(ValueError):
            validate_decision(decision, target)
        decision = copy.deepcopy(self.decisions[0])
        decision["url"] = "https://www.sec.gov.evil.example/notice"
        with self.assertRaises(ValueError):
            validate_decision(decision, target)

    def test_repeat_build_preserves_baseline_and_is_deterministic(self):
        before = self.base.read_bytes()
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            build(ROOT, ROOT / "data/ca-gt74/decisions-followup-02.json", out)
            regenerated = read(out / "data/ca-announcement-groundtruth-v3.1-followup-02.json")
            self.assertEqual(regenerated, self.gt)
        self.assertEqual(before, self.base.read_bytes())


if __name__ == "__main__":
    unittest.main()
