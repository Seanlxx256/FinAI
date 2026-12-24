import json
import tempfile
import unittest
from pathlib import Path
from tools.ca_ops_report import build_alerts, cost_per_case, generate


class OpsReportTests(unittest.TestCase):
    def test_cost_per_case(self):
        self.assertEqual(cost_per_case(0.42, 40), 0.0105)
        self.assertEqual(cost_per_case(0, 0), 0.0)

    def test_alerts_flag_failures_and_blocked_sources(self):
        metrics = {"dividend": {"failures": [{"ticker": "MCD", "announcement_date": "2026-09-17"}]},
                   "non_dividend": {"overlay_cases": 11, "clean_cases": 8, "clean_pass": 5, "cases": 19,
                                    "full_pass": 8, "pit_pass": 11, "pit_cases": 17},
                   "canada": {"blocked": 2}}
        ir = {"review": ["MCD", "AZO"], "last_verified_coverage": "46/46"}
        ledger = {"daily_watch_checkpoints": 0, "conflicts": 0}
        alerts = build_alerts(metrics, ir, ledger, {"daily_watch_checkpoints": 3})
        areas = [a["area"] for a in alerts]
        self.assertIn("dividend", areas)
        self.assertIn("ir_registry", areas)
        self.assertIn("canada", areas)
        self.assertIn("daily_watch", areas)
        self.assertTrue(any("holdout" in a["message"] for a in alerts))

    def test_generate_end_to_end(self):
        with tempfile.TemporaryDirectory() as td:
            payload = generate(Path(td) / "latest.json", Path(td) / "ops.md", history=False)
            self.assertEqual(payload["metrics"]["dividend"]["pass"], 36)
            self.assertEqual(payload["metrics"]["canada"]["pass"], 19)
            self.assertEqual(payload["metrics"]["non_dividend"]["pit_pass"], 18)
            self.assertEqual(payload["ir"]["last_verified_coverage"], "46/46")
            self.assertEqual(len(payload["ir"]["review"]), 8)
            self.assertEqual(payload["counts"]["rows"], 353)  # 229 CA11 + 80 legacy + 18 CA-expanded + 6 English + 20 holdout
            self.assertEqual(payload["counts"]["verified"], 302)
            self.assertLess(payload["versions"]["snapshot_total_bytes"], 2 * 1024 * 1024)
            self.assertIn("CA Ops Report", (Path(td) / "ops.md").read_text())


if __name__ == "__main__":
    unittest.main()
