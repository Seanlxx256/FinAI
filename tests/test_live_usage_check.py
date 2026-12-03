from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from d2d.ai.client import EnvHttpClient
from d2d.ai.usage import scope
from tools.check_aapl_usage import reconcile, run


class SingleStockUsageTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name)
        self.db = self.path / "usage.sqlite"
        self.client = EnvHttpClient("https://api.openai.com/v1/chat/completions", "dummy", "gpt-4.1-mini",
                                    usage_db=self.db)
        self.opener = MagicMock()
        cfg = patch("tools.check_aapl_usage.configure", return_value=(self.client, {"configuration": "ready"}))
        cfg.start()
        self.addCleanup(cfg.stop)
        file_settings = patch("tools.check_aapl_usage.read_env_file", return_value={})
        file_settings.start()
        self.addCleanup(file_settings.stop)
        http = patch("d2d.ai.client.urllib.request.build_opener", return_value=self.opener)
        http.start()
        self.addCleanup(http.stop)
        self.receipt = {"prompt_tokens": 1000, "completion_tokens": 100, "total_tokens": 1100,
                        "prompt_tokens_details": {"cached_tokens": 200, "other": "private"}, "unknown": "private"}
        self.reply(self.receipt)

    def reply(self, usage):
        self.opener.open.return_value.__enter__.return_value.read.return_value = json.dumps({
            "choices": [{"message": {"content": "private model text"}, "finish_reason": "stop"}], "usage": usage
        }).encode()

    def test_real_client_boundary_and_marginal_cost_with_other_activity(self):
        with scope(task="other", tickers=("AAPL", "MSFT")):
            self.client.complete(system="test", user="fixture", max_output_tokens=5, timeout=1)
        result = run(self.path, allow_prompt=False)
        self.assertEqual(result["status"], "passed")
        self.assertTrue(all(result["checks"].values()))
        day = result["aggregates"]["day"]
        stock = result["aggregates"]["stock"]
        self.assertEqual(day["including_event"]["priced_subtotal_usd"], "0.001000000")
        self.assertEqual(stock["including_event"]["priced_subtotal_usd"], "0.000750000")
        self.assertEqual(day["event_contribution_usd"], stock["event_contribution_usd"])
        self.assertEqual(day["event_contribution_usd"], "0.000500000")
        self.assertNotIn("private", (self.path / "provider-usage.json").read_text())
        self.assertEqual(run(self.path, allow_prompt=False), result)
        self.assertEqual(self.opener.open.call_count, 2)  # One unrelated call plus one accepted probe.
        # A mismatch must be visible even if the aggregate is internally consistent.
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("UPDATE llm_event SET input_tokens=input_tokens+1 WHERE id=?", (result["event_id"],))
        altered = run(self.path, allow_prompt=False)
        self.assertEqual(altered["status"], "mismatch")
        self.assertFalse(altered["checks"]["provider_input"])
        self.assertFalse(altered["checks"]["stock_reported_input_tokens"])
        self.assertEqual(self.opener.open.call_count, 2)

    def test_missing_usage_and_interrupted_delivery_never_resend(self):
        self.reply({})
        self.assertEqual(run(self.path, allow_prompt=False)["status"], "unconfirmed")
        self.assertEqual(run(self.path, allow_prompt=False)["status"], "unconfirmed")
        self.opener.open.assert_called_once()
        marker = json.loads((self.path / "request.json").read_text())
        marker["event_id"] = "reserved-before-crash"
        self.assertEqual(reconcile(self.path, marker)["reason"], "no matching ledger entry")
