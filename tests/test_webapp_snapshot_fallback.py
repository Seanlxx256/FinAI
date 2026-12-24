import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "webapp"))


class SnapshotFallbackTests(unittest.TestCase):
    def test_build_dividends_from_committed_snapshot_when_live_run_missing(self):
        import build_data
        from tools.refresh_webapp import SNAPSHOT_DIR
        with mock.patch.object(build_data, "RUN", SNAPSHOT_DIR):
            rows, summary = build_data.build_dividends()
        self.assertEqual(len(rows), 40)
        self.assertEqual(sumary_count(summary), 36)
        self.assertEqual(rows[0]["region"], "US")
        self.assertTrue(all(r["ca_type"] == "CASH_DIVIDEND" for r in rows))

    def test_pick_run_falls_back_to_snapshot(self):
        from tools import refresh_webapp
        with mock.patch.object(refresh_webapp, "candidate_runs", lambda explicit=None: []):
            run = refresh_webapp.pick_run()
        self.assertEqual(run, refresh_webapp.SNAPSHOT_DIR)
        self.assertGreater(refresh_webapp.run_mtime(run), 0)

    def test_snapshot_summary_matches_rows(self):
        rows = json.loads((ROOT / "reports/run-snapshot-2026-12-16/dividend-webapp-rows.json").read_text(encoding="utf-8"))
        summary = json.loads((ROOT / "reports/run-snapshot-2026-12-16/dividend-summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["benchmark_cases"], len(rows))
        self.assertEqual(summary["pass"], sum(1 for r in rows if r["status"] == "verified"))

    def test_build_ca11_blind_from_committed_snapshot(self):
        import build_data
        rows, summary = build_data.build_ca11_blind(build_data.CA11_SNAPSHOT_DIR)
        self.assertEqual(len(rows), 229)
        self.assertEqual(summary["events"], 229)
        self.assertEqual(summary["event_found"], 226)
        self.assertEqual(summary["value_hits"], 735)
        self.assertEqual(summary["value_total"], 746)
        self.assertEqual(summary["strict_explicit_value_hits"], 583)
        self.assertEqual(summary["status_hits"], 945)
        self.assertEqual(summary["status_total"], 976)
        self.assertEqual(summary["fabricated_fields"], 11)
        self.assertEqual(len({r["ca_type"] for r in rows}), 11)
        self.assertTrue(all(r["suite"] == "ca11_blind" for r in rows))
        self.assertNotIn("[object Object]", json.dumps(rows, ensure_ascii=False))

    def test_pick_blind_run_prefers_committed_snapshot(self):
        from tools import refresh_webapp
        with mock.patch.dict("os.environ", {}, clear=False):
            os_env = dict(__import__("os").environ)
            os_env.pop("CA_BLIND_RUN_DIR", None)
            with mock.patch.dict("os.environ", os_env, clear=True):
                blind = refresh_webapp.pick_blind_run()
        pointer = json.loads(refresh_webapp.POINTER.read_text(encoding="utf-8"))
        expected = refresh_webapp.resolve_stored_path(pointer.get("blind_run_dir"))
        self.assertEqual(blind, expected)
        self.assertTrue(refresh_webapp.is_valid_blind_dir(blind))
        # Without a pointer, fall back to the historical committed snapshot.
        with mock.patch.object(refresh_webapp, "POINTER", ROOT / "data/missing-pointer.json"):
            with mock.patch.dict("os.environ", {}, clear=False):
                os_env = dict(__import__("os").environ)
                os_env.pop("CA_BLIND_RUN_DIR", None)
                with mock.patch.dict("os.environ", os_env, clear=True):
                    fallback = refresh_webapp.pick_blind_run()
        self.assertEqual(fallback, refresh_webapp.CA11_SNAPSHOT_DIR)
        self.assertGreater(refresh_webapp.blind_mtime(blind), 0)

    def test_committed_webapp_bundle_consistency(self):
        raw_json = (ROOT / "webapp/data.json").read_text(encoding="utf-8")
        data = json.loads(raw_json)
        raw_js = (ROOT / "webapp/data.js").read_text(encoding="utf-8").strip()
        payload = json.loads(raw_js.split("=", 1)[1].rstrip(";"))
        self.assertEqual(payload, data)
        self.assertEqual(data["default_suite"], "all")
        self.assertEqual(len(data["rows"]), 353)
        self.assertEqual(sum(1 for r in data["rows"] if r.get("suite") == "ca11_blind"), 229)
        self.assertEqual(sum(1 for r in data["rows"] if r.get("suite") == "legacy"), 80)
        self.assertEqual(sum(1 for r in data["rows"] if r.get("suite") == "canada_expanded"), 18)
        self.assertEqual(sum(1 for r in data["rows"] if r.get("suite") == "english_pilot"), 6)
        self.assertEqual(sum(1 for r in data["rows"] if r.get("suite") == "holdout"), 20)
        self.assertNotIn("[object Object]", raw_json)


def sumary_count(summary):
    return summary.get("pass", 0)


if __name__ == "__main__":
    unittest.main()
