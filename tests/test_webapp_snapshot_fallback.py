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
        rows = json.loads((ROOT / "reports/run-snapshot-2026-12-16/dividend-webapp-rows.json").read_text())
        summary = json.loads((ROOT / "reports/run-snapshot-2026-12-16/dividend-summary.json").read_text())
        self.assertEqual(summary["benchmark_cases"], len(rows))
        self.assertEqual(summary["pass"], sum(1 for r in rows if r["status"] == "verified"))


def sumary_count(summary):
    return summary.get("pass", 0)


if __name__ == "__main__":
    unittest.main()
