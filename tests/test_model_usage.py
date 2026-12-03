from argparse import Namespace
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from decimal import Decimal
import json
import io
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch
import urllib.error

from d2d.ai.cache import ExtractionCache
from d2d.ai.client import EnvHttpClient, ModelResponse
from d2d.ai.config import smoke_test
from d2d.ai.references import ReferenceInput
from d2d.ai.shadow import run_shadow
from d2d.ai.shared_client import SharedClient
from d2d.ai.usage import ROOT, report, scope
from d2d.model import Security
from d2d.us_sec_smoke import run_sec_smoke
from implementation_handoff.us_batch_recall.replay import run_model
from test_ai_shadow import make_claim, make_doc


class ModelUsageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = self.root / "ledger.sqlite"
        self.client = EnvHttpClient("https://api.openai.com/v1/chat/completions", "PRIVATE_KEY", "gpt-4.1-mini",
                                    usage_db=self.db)
        self.kwargs = dict(system="PRIVATE_SYSTEM", user="PRIVATE_PROMPT", max_output_tokens=32, timeout=2)

    def provider(self, *outcomes):
        opener = MagicMock()
        replies = []
        for item in outcomes:
            if isinstance(item, Exception):
                replies.append(item)
            else:
                reply = MagicMock()
                reply.__enter__.return_value.read.return_value = json.dumps(item).encode()
                replies.append(reply)
        opener.open.side_effect = replies
        return patch("d2d.ai.client.urllib.request.build_opener", return_value=opener)

    def payload(self):
        return {"choices": [{"message": {"content": "PRIVATE_RESULT"}, "finish_reason": "stop"}],
                "model": "gpt-4.1-mini-2025-04-14", "usage": {"prompt_tokens": 1000, "completion_tokens": 100,
                                                             "prompt_tokens_details": {"cached_tokens": 200}}}

    def events(self):
        return list(reversed(report(self.db, group="events")["rows"]))

    def test_reported_tokens_cached_discount_and_snapshot_price(self):
        with self.provider(self.payload()), scope(task="claim-review", task_id="case-1", tickers=["AAPL"]):
            response = self.client.complete(**self.kwargs)
        event, = self.events()
        self.assertEqual(event["id"], response.usage_event_id)
        self.assertEqual((event["tickers"], event["task_id"], event["input_tokens"], event["cached_input_tokens"],
                          event["output_tokens"]), (["AAPL"], "case-1", 1000, 200, 100))
        self.assertEqual(event["estimated_cost_usd"], "0.000500000")
        self.assertEqual(event["rate"]["cached_input"], "0.10")
        self.assertEqual(self.db.stat().st_mode & 0o077, 0)
        for secret in (b"PRIVATE_SYSTEM", b"PRIVATE_KEY", b"PRIVATE_PROMPT", b"PRIVATE_RESULT"):
            self.assertNotIn(secret, self.db.read_bytes())
        # Prices subsequently changing never revalue a saved request.
        self.client.usage_store.prices = self.root / "missing.json"
        self.assertEqual(report(self.db)["rows"][0]["estimated_cost_usd"], "0.000500000")

    def test_missing_usage_missing_price_and_known_usage_on_failed_response(self):
        partial = self.payload()
        partial["usage"] = {"prompt_tokens": 19}
        malformed = self.payload()
        malformed["choices"] = []
        unknown_model = dict(self.payload(), model="new-version")
        with self.provider(partial, malformed, unknown_model, dict(self.payload(), service_tier="priority")):
            for _ in range(4):
                self.client.complete(**self.kwargs)
        a, b, c, d = self.events()
        self.assertEqual((a["input_basis"], a["output_basis"], a["input_tokens"], a["output_tokens"]),
                         ("reported", "estimated", 19, 4))
        self.assertEqual((b["state"], b["basis"], b["estimated_cost_usd"]), ("failed", "reported", "0.000500000"))
        for item in (c, d):
            self.assertIsNone(item["estimated_cost_usd"])
        group, = report(self.db)["rows"]
        self.assertEqual((group["reported_input_tokens"], group["estimated_output_tokens"]), (3019, 4))
        self.assertIsNone(group["estimated_cost_usd"])
        self.assertEqual(group["unpriced_events"], 2)

    def test_shadow_retry_and_extraction_cache_link_to_provider_event(self):
        claim, doc = make_claim(), make_doc()
        cache = ExtractionCache(self.root / "cache")
        args = dict(production_status="PENDING_EVIDENCE", client=self.client, cache=cache, enabled=True,
                    priority_ids={doc.doc_id}, extraction_only=True)
        security = Security(ticker="AAPL", resolved=True)
        transient = urllib.error.HTTPError(self.client.endpoint, 503, "PRIVATE_ERROR", {}, None)
        with self.provider(transient, self.payload()):
            run_shadow(claim, security, [doc], [], **args)
            run_shadow(claim, security, [doc], [], **args)
        failed, ok, hit = self.events()
        self.assertEqual([r["state"] for r in (failed, ok, hit)], ["failed", "succeeded", "cache_hit"])
        self.assertEqual(ok["retry_of"], failed["id"])
        self.assertEqual((failed["operation"], ok["attempt"]), (ok["operation"], 2))
        self.assertEqual(hit["origin_id"], ok["id"])
        self.assertEqual((hit["cache_layer"], hit["input_tokens"], hit["estimated_cost_usd"]),
                         ("extraction", 0, "0.000000000"))
        self.assertEqual((ok["document_id"], ok["tickers"], ok["task_id"]), (doc.sha256, ["AAPL"], claim.case_id))
        self.assertIsNone(failed["output_tokens"])
        self.assertEqual(failed["error_kind"], "http_503")
        self.assertNotIn(b"PRIVATE_ERROR", self.db.read_bytes())
        totals, = report(self.db)["rows"]
        self.assertEqual((totals["api_attempts"], totals["cache_hit"], totals["retry_steps"]), (2, 1, 1))
        self.assertIsNone(totals["estimated_cost_usd"])

    def test_provider_usage_attached_to_http_failure_and_explicit_zero(self):
        body = json.dumps({"error": {"message": "PRIVATE_ERROR_BODY"}, "usage": self.payload()["usage"]}).encode()
        failure = urllib.error.HTTPError(self.client.endpoint, 500, "failed", {}, io.BytesIO(body))
        empty = dict(self.payload(), usage={"prompt_tokens": 0, "completion_tokens": 0})
        with self.provider(failure, empty):
            self.client.complete(**self.kwargs)
            self.client.complete(**self.kwargs)
        bad, zero = self.events()
        self.assertEqual((bad["state"], bad["error_kind"], bad["estimated_cost_usd"]),
                         ("failed", "http_500", "0.000500000"))
        self.assertNotIn(b"PRIVATE_ERROR_BODY", self.db.read_bytes())
        self.assertEqual((zero["basis"], zero["estimated_cost_usd"]), ("reported", "0.000000000"))

    def test_reuse_of_preledger_result_keeps_key_without_inventing_origin(self):
        from d2d.batch_audit import digest
        path = self.root / "old.sqlite"
        key = digest([self.client.model_id, self.kwargs["system"], self.kwargs["user"], self.kwargs["max_output_tokens"]])
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE reservation(request TEXT PRIMARY KEY,model TEXT,started TEXT,charge INTEGER,state TEXT,result TEXT)")
            db.execute("INSERT INTO reservation VALUES(?,?,?,?,?,?)",
                       (key, self.client.model_id, "2026-12-01", 25, "done", '{"text":"old cached response"}'))
        with patch.object(self.client, "_send", side_effect=AssertionError("unexpected send")):
            self.assertTrue(SharedClient(path, self.client, 1, 25).complete(**self.kwargs).cached)
        old, = self.events()
        self.assertEqual((old["cache_layer"], old["request_hash"], old["origin_id"]), ("shared", key, None))

    def test_shared_cache_restart_and_legacy_data(self):
        # Include an old-format reservation and use a single file for both stores.
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("CREATE TABLE reservation(request TEXT PRIMARY KEY,model TEXT,started TEXT,charge INTEGER,state TEXT,result TEXT)")
        wrapped = SharedClient(self.db, self.client, 1, 1000)
        with self.provider(self.payload()):
            first = wrapped.complete(**self.kwargs)
        restarted = SharedClient(self.db, self.client, 1, 1000)
        with patch.object(self.client, "_send", side_effect=AssertionError("unexpected send")):
            hit = restarted.complete(**self.kwargs)
            blocked = restarted.complete(**dict(self.kwargs, user="other"))
        original, reuse, refusal = self.events()
        self.assertEqual((original["id"], reuse["origin_id"], hit.usage_event_id),
                         (first.usage_event_id, original["id"], reuse["id"]))
        self.assertTrue(hit.cached)
        self.assertEqual((refusal["state"], blocked.error_kind), ("suppressed", "shared_budget_exhausted"))
        self.assertEqual(report(self.db)["rows"][0]["api_attempts"], 1)

    def test_interruption_retains_unresolved_attempt_and_suppresses_resend(self):
        shared = SharedClient(self.root / "reservations.sqlite", self.client, 5, 10000)
        with patch.object(self.client, "_send", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            shared.complete(**self.kwargs)
        with patch.object(self.client, "_send", side_effect=AssertionError("unexpected send")):
            shared.complete(**self.kwargs)
        pending, suppressed = self.events()
        self.assertEqual((pending["state"], pending["finished"], pending["estimated_cost_usd"]), ("started", None, None))
        self.assertEqual((suppressed["error_kind"], suppressed["origin_id"]), ("previous_request_uncertain", pending["id"]))

    def test_checkpoint_resume_and_system_smoke(self):
        checkpoint = {}
        state = checkpoint, lambda: None
        prepared = ReferenceInput([], "sys", "usr", {}, 0)
        with self.provider(self.payload()), scope(task="us-batch-recall", tickers=("MSFT",)):
            args = Namespace(max_calls=1, token_budget=1000)
            one = run_model(prepared, "filing-a", self.client, state, args)
            self.assertEqual(run_model(prepared, "filing-a", self.client, state, args), one)
        with self.provider(self.payload()):
            smoke_test(self.client)
        original, resume, diagnostic = self.events()
        self.assertEqual((resume["origin_id"], resume["cache_layer"], resume["tickers"]),
                         (original["id"], "replay_checkpoint", ["MSFT"]))
        self.assertEqual((diagnostic["task"], diagnostic["tickers"]), ("model-check", []))

    def test_sec_smoke_tickers_and_document_tasks(self):
        with self.provider(self.payload(), self.payload()):
            run_sec_smoke(ROOT, self.client)
        rows = self.events()
        self.assertEqual({r["tickers"][0] for r in rows}, {"AAPL", "MAIN"})
        self.assertTrue(all(r["task"] == "sec-shadow-smoke" and r["document_id"] and r["task_id"] for r in rows))

    def test_multistock_concurrency_allocation_and_calendar(self):
        response = dict(text="ok", model_id=self.client.model_id, usage_known=True, input_tokens=7, output_tokens=3)
        def worker(i):
            with scope(task="us-batch", task_id=str(i), tickers=["MSFT", "AAPL", "MSFT"]):
                self.client.complete(**self.kwargs)
        with patch.object(self.client, "_send", side_effect=lambda *args: ModelResponse(**response)):
            with ThreadPoolExecutor(max_workers=4) as pool:
                list(pool.map(worker, range(8)))
        self.assertEqual(len(self.events()), 8)
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("UPDATE llm_event SET started='2026-12-02T16:00:00.000000+00:00'")
        daily, = report(self.db, day="2026-12-03")["rows"]
        self.assertEqual(report(self.db, day="2026-12-03", timezone_name="UTC")["rows"], [])
        stocks = report(self.db, group="day-ticker", day="2026-12-03")["rows"]
        self.assertEqual(report(self.db, group="ticker")["distinct_api_attempts"], 8)
        self.assertEqual([r["ticker"] for r in stocks], ["AAPL", "MSFT"])
        self.assertEqual(sum(r["reported_input_tokens"] for r in stocks), 56)
        self.assertEqual(sum(Decimal(r["estimated_cost_usd"]) for r in stocks), Decimal(daily["estimated_cost_usd"]))
        self.assertEqual(report(self.db, ticker="MSFT")["rows"][0]["reported_input_tokens"], 24)
        cmd = [sys.executable, str(ROOT/"cli.py"), "model-usage", "--db", str(self.db), "--group", "day-ticker",
               "--day", "2026-12-03", "--ticker", "msft"]
        self.assertEqual(json.loads(subprocess.check_output(cmd))["rows"], [stocks[1]])

    def test_accounting_preflight_and_read_only_empty_report(self):
        self.assertEqual(report(self.db)["rows"], [])
        self.assertFalse(self.db.exists())
        self.client.usage_store.prices = self.root / "absent"
        with patch.object(self.client, "_send") as network:
            response = self.client.complete(**self.kwargs)
            network.assert_not_called()
        self.assertEqual((response.error_kind, self.events()[0]["state"]), ("invalid_price_table", "suppressed"))
        self.client.usage_store.path = self.root
        with patch.object(self.client, "_send") as network:
            result = smoke_test(self.client)
            self.assertEqual((result["status"], result["network_requests"]), ("usage_ledger_unavailable", 0))
            network.assert_not_called()
