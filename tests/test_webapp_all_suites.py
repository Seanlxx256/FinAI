import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class AllSuitesWebappTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT / "webapp/data.json").read_text())
        self.rows = self.data["rows"]
        self.s = self.data["summary"]

    def test_all_suites_rows_and_default(self):
        self.assertEqual(len(self.rows), 353)
        self.assertEqual(self.data["default_suite"], "all")
        self.assertEqual(self.s["all_suites"], {"ca11_blind": 229, "legacy": 80, "canada_expanded": 18, "english_pilot": 6, "holdout": 20})
        self.assertEqual(self.s["all_cases"], 353)
        self.assertEqual([x["id"] for x in self.data["suites"]][:2], ["all", "ca11_blind"])
        self.assertEqual(len(self.data["rows"]), self.s["all_cases"])

    def test_holdout_rows_have_both_modes(self):
        rows = [r for r in self.rows if r.get("suite") == "holdout"]
        self.assertEqual(len(rows), 20)
        self.assertEqual(sum(1 for r in rows if r["gt_match"]), 14)
        self.assertEqual(sum(1 for r in rows if r["status"] == "verified"), 14)
        for r in rows:
            self.assertEqual(len(r["mode_results"]), 2)
            self.assertEqual(r["mode_results"][0]["mode"], "auto_ir")
            self.assertEqual(r["mode_results"][1]["mode"], "registry_off")
            self.assertEqual(r["mode_results"][0]["success"], r["gt_match"])
        self.assertEqual(self.s["holdout"]["auto_pass"], 14)
        self.assertEqual(self.s["holdout"]["registry_off_pass"], 5)
        self.assertEqual(self.s["holdout"]["recovered"], ["CAT", "GIS", "LMT", "MDT", "MO", "PCAR", "QCOM", "UNP", "UPS"])
        self.assertEqual(self.s["holdout"]["field_accuracy_auto"]["record_date"], 14)
        self.assertEqual(self.s["holdout"]["field_accuracy_registry_off"]["record_date"], 5)
        self.assertEqual(self.s["holdout"]["auto_wall_minutes"], 16.2)

    def test_canada_expanded_and_english(self):
        cx = [r for r in self.rows if r.get("suite") == "canada_expanded"]
        self.assertEqual(len(cx), 18)
        self.assertTrue(all(r["status"] == "verified" and r["gt_match"] for r in cx))
        self.assertTrue(all(r["region"] == "CA" for r in cx))
        en = [r for r in self.rows if r.get("suite") == "english_pilot"]
        self.assertEqual(len(en), 6)
        self.assertTrue(all(r["status"] == "verified" and r["gt_match"] for r in en))
        self.assertEqual({r["region"] for r in en}, {"AU", "HK"})
        self.assertIn("t1f-only", en[0]["tier_mode"])
        self.assertEqual(en[0]["tier_mode"]["t1f-only"]["pass"], 4)
        self.assertEqual(self.s["english_pilot"]["ablation"]["t1f-only"]["core_pass"], 4)
        self.assertEqual(self.s["canada_expanded"]["pass"], 18)

    def test_ca11_completeness_and_all_verified(self):
        c = self.s["ca11_blind"]["completeness"]
        self.assertEqual([c[k] for k in ("A", "B", "C", "D")], [119, 88, 22, 0])
        self.assertEqual((c["passed"], c["evaluated"]), (207, 229))
        self.assertAlmostEqual(c["accuracy"], 207 / 229)
        self.assertEqual(c["value_and_status_passed"], 192)
        self.assertEqual(c["complete_with_status_issues"], 15)
        self.assertEqual((c["event_missing"], c["event_found_fields_incomplete"]), (12, 10))
        groups = {}
        for r in self.rows:
            if r.get("suite") == "ca11_blind":
                groups[r["completeness_group"]] = groups.get(r["completeness_group"], 0) + 1
        # 229 candidates no longer contain D-only rows (old D delisting/suspension
        # universe is now scored in the candidate GT), so D is absent from the
        # row group counter.
        self.assertEqual(groups, {"A": 119, "B": 88, "C": 22})
        self.assertEqual(self.s["ca11_blind"]["verified"], 197)
        self.assertEqual(self.s["all_verified"], 302)
        self.assertEqual(sum(1 for r in self.rows if r["status"] == "verified"), 302)

    def test_legacy_and_ca11_unchanged(self):
        self.assertEqual(sum(1 for r in self.rows if r.get("suite") == "ca11_blind"), 229)
        self.assertEqual(sum(1 for r in self.rows if r.get("suite") == "legacy"), 80)
        self.assertEqual(self.s["pass"], 36)
        self.assertEqual(self.s["overall_pass"], 67)
        self.assertEqual(self.s["overall_cases"], 80)
        self.assertEqual(self.s["ca11_blind"]["events"], 229)
        self.assertEqual(self.s["ca11_blind"]["event_found"], 217)


if __name__ == "__main__":
    unittest.main()
