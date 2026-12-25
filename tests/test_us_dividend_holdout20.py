import hashlib
import json
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
from d2d.contract import derive_ex_date
from tools.run_incident_tasks import load_incidents


class Holdout20Tests(unittest.TestCase):
    def setUp(self):
        self.gt = json.loads((ROOT / "data/us-dividend-holdout-20-gt.json").read_text())
        self.events = self.gt["events"]
        self.results = json.loads((ROOT / "reports/us-dividend-holdout-20-results.json").read_text())
        self.summary = json.loads((ROOT / "data/us-dividend-holdout-20-summary.json").read_text())

    def test_cohort_is_disjoint_from_known_universe(self):
        tickers = [e["ticker"] for e in self.events]
        self.assertEqual(len(tickers), 20)
        self.assertEqual(len(set(tickers)), 20)
        known = set((ROOT / "data/watchlists/jglo-us-46/universe.txt").read_text().split())
        for path in (ROOT / "data/watchlists").glob("*/universe.txt"):
            # Holdout itself and the aggregate US daily-watch pool (which
            # deliberately includes every evaluated name, holdouts included)
            # are not independent selection universes.
            if "holdout-20" in str(path) or "us-daily-watch" in str(path):
                continue
            known |= set(path.read_text().split())
        self.assertFalse(set(tickers) & known)

    def test_gt_core6_and_t_plus_1_ex_date(self):
        self.assertEqual(self.gt["protocol"]["window"], ["2025-12-01", "2026-12-07"])
        for e in self.events:
            self.assertEqual(e["family"], "CASH_DIVIDEND")
            self.assertTrue(e["source_url"].startswith("https://"))
            self.assertTrue(e["quote"])
            self.assertEqual(e["currency"], "USD")
            expected_ex, _ = derive_ex_date(date.fromisoformat(e["record_date"]), ())
            self.assertEqual(e["ex_date"], expected_ex.isoformat(), e["ticker"])
            self.assertGreaterEqual(e["announcement_date"], "2025-12-01")
            self.assertLessEqual(e["announcement_date"], "2026-12-07")

    def test_freeze_matches_files(self):
        freeze = json.loads((ROOT / "data/us-dividend-holdout-20-freeze.json").read_text())
        paths = {
            "gt_json": ROOT / "data/us-dividend-holdout-20-gt.json",
            "gt_csv": ROOT / "data/us-dividend-holdout-20-gt.csv",
            "gt_sqlite": ROOT / "data/us-dividend-holdout-20.sqlite",
            "protocol": ROOT / "data/watchlists/us-dividend-holdout-20-2026-12-16/protocol.json",
            "universe": ROOT / "data/watchlists/us-dividend-holdout-20-2026-12-16/universe.txt",
        }
        for key, path in paths.items():
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), freeze[key], key)

    def test_loader_returns_20_core6_incidents(self):
        inc = load_incidents(ROOT / "data/us-dividend-holdout-20.sqlite", date(2025, 12, 1), date(2026, 12, 7))
        self.assertEqual(len(inc), 20)
        for item in inc:
            self.assertEqual(set(item["core"]), {"announcement_date", "amount_per_share", "record_date", "payment_date", "ex_date", "currency"})
            self.assertEqual(item["optional"], {})

    def test_rules_only_results_field_pattern(self):
        self.assertEqual(len(self.results), 20)
        ok = {r["ticker"] for r in self.results if r["success"]}
        self.assertEqual(ok, {"ABT", "BAX", "CPB", "GS", "HLT"})
        for r in self.results:
            self.assertTrue(r["runner_ok"])
            self.assertEqual(r["head"][:9], "34d714300")
            self.assertFalse({"announcement_date", "amount_per_share", "currency"} & set(r["missing"]))
            if not r["success"]:
                self.assertEqual(r["missing"], ["record_date", "payment_date", "ex_date"])
        self.assertEqual(sum(1 for r in self.results if r["success"]), 5)
        h = self.summary["holdout"]
        self.assertEqual((h["n"], h["pass"]), (20, 5))
        self.assertEqual(h["field_accuracy"]["record_date"], 5)
        self.assertEqual(h["field_accuracy"]["amount_per_share"], 20)
        self.assertEqual(self.summary["benchmark_40"]["pass"], 36)

    def test_auto_ir_q4_ablation(self):
        auto = json.loads((ROOT / "reports/us-dividend-holdout-20-auto-results.json").read_text())
        self.assertEqual(len(auto), 20)
        passes = {r["ticker"] for r in auto if r["success"]}
        # 2026-12-18: CAT (Q4 yearless dates), LMT/MDT (newsroom routing), UNP
        # (publisher date class) recover; BLK/SO were blocked by transient robots
        # 403 on the Q4 hosts during this run.
        self.assertEqual(passes, {"ABT", "BAX", "CAT", "CPB", "GIS", "GS", "HLT", "LMT", "MDT", "MO", "PCAR", "QCOM", "UNP", "UPS"})
        for r in auto:
            self.assertEqual(r["head"][:9], "47e274cb8")
            if r["ticker"] == "BLK" and not r["success"]:
                self.assertEqual(set(r["missing"]), {"record_date", "payment_date", "ex_date", "currency"})
            else:
                self.assertFalse({"announcement_date", "amount_per_share", "currency"} & set(r["missing"]))
            if not r["success"]:
                self.assertTrue({"record_date", "payment_date", "ex_date"} <= set(r["missing"]), r["ticker"])
        h = self.summary["holdout_auto_ir"]
        self.assertEqual((h["n"], h["pass"]), (20, 14))
        self.assertEqual(h["previous_round_pass"], 12)
        self.assertEqual(h["recovered_this_round"], ["CAT", "LMT", "MDT", "UNP"])
        self.assertEqual(h["field_accuracy"]["record_date"], 14)
        self.assertEqual(h["recovered_vs_no_registry"], ["CAT", "GIS", "LMT", "MDT", "MO", "PCAR", "QCOM", "UNP", "UPS"])
        sources = json.loads((ROOT / "data/watchlists/us-dividend-holdout-20-2026-12-16/auto_sources.json").read_text())
        self.assertEqual(len(sources), 20)
        self.assertEqual(sum(1 for e in sources.values() if e.get("status") == "verified"), 18)
        self.assertEqual(sum(1 for e in sources.values() if e.get("platform") == "Q4"), 9)
        self.assertEqual(sum(1 for e in sources.values() if (e.get("q4_feed") or {}).get("count")), 8)
        manifest = json.loads((ROOT / "data/watchlists/us-dividend-holdout-20-2026-12-16/auto_registry_manifest.json").read_text())
        self.assertEqual(len(manifest), 20)
        self.assertEqual(sum(1 for v in manifest.values() if v.get("ir_home")), 19)
        self.assertEqual(sum(1 for v in manifest.values() if v.get("reason") == "q4_feed_origin"), 8)

    def test_report_and_protocol_present(self):
        self.assertTrue((ROOT / "reports/us-dividend-holdout-20-2026-12-16.md").is_file())
        protocol = json.loads((ROOT / "data/watchlists/us-dividend-holdout-20-2026-12-16/protocol.json").read_text())
        self.assertIn("absent from data/watchlists/jglo-us-46", protocol["registry_condition"])
        self.assertIn("no issuer IR routing", protocol["registry_condition"])
        self.assertEqual(len((ROOT / "data/watchlists/us-dividend-holdout-20-2026-12-16/universe.txt").read_text().split()), 20)


if __name__ == "__main__":
    unittest.main()
