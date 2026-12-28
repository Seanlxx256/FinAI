import json
import tempfile
import unittest
from pathlib import Path
from tools.build_daily_webapp import build
from tools.run_ca_daily_batch import _trusted_source_urls


class DailyHistoryTest(unittest.TestCase):
    def test_history_exceeds_30(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for i in range(1, 32):
                day = f"2026-01-{i:02}"
                (root / day).mkdir()
                (root / day / "summary.json").write_text(json.dumps({
                    "schema_version": "ca-daily-watch-v1", "us_session_date": day, "status": "COMPLETE"
                }))
            data = build(root)
            self.assertEqual(31, len(data["history"]))
            self.assertEqual("2026-01-31", data["latest_session"])
            self.assertEqual(11, len(data["required_fields"]))
            self.assertEqual(2, len(build(root, 2)["history"]))

    def test_recovered_ir_requires_dated_proof(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "source-diagnostics").mkdir()
            receipt = {"dated_articles": [{"url":"https://ir.example.org/item", "published":"2026-09-28"}]}
            recovery = {"source_receipt": receipt, "origin_proof":{"home":"https://ir.example.org"}, "status":"FOUND"}
            path = root / "source-diagnostics" / "task.json"
            def save():
                path.write_text(json.dumps({"securities":[{"origin_recovery":recovery}]}))
            save()
            self.assertEqual({"https://ir.example.org/item"}, _trusted_source_urls(root, "2026-09-28"))
            self.assertFalse(_trusted_source_urls(root, "2026-09-27"))
            del recovery["origin_proof"]
            save()
            self.assertFalse(_trusted_source_urls(root, "2026-09-28"))
