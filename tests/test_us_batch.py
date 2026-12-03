import hashlib
import json
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from d2d import us_batch
from d2d.net import Fetcher, Recorder
from d2d.sources.sec import TICKER_MAP_URL, SUBMISSIONS_URL


class USBatchTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.db = self.root / "work.sqlite"
        self.cache = self.root / "snapshots"
        self.cache.mkdir()

    def snapshot(self, name, amount, *, write=True):
        url = f"https://www.sec.gov/Archives/{name}.htm"
        raw = (f"<html><body><p>The Board declared a cash dividend of ${amount} per share, payable "
               "July 10, 2026 to stockholders of record on June 24, 2026.</p></body></html>").encode()
        digest = hashlib.sha256(raw).hexdigest()
        key = hashlib.sha256(url.encode()).hexdigest()
        path = self.cache / key[:2] / key
        if write:
            path.parent.mkdir(exist_ok=True)
            path.with_suffix(".body").write_bytes(raw)
            path.with_suffix(".json").write_text(json.dumps({
                "url": url, "sha256": digest, "content_type": "text/html; charset=utf-8", "http_status": 200,
            }))
        return {"url": url, "sha256": digest, "source_type": "REGULATOR", "publication_date": "2026-06-10"}

    def initialize(self, a, b):
        manifest = {"mode": "replay", "start": "2026-06-01", "end": "2026-06-30",
                    "securities": [{"ticker": ticker, "sec": {"status": "examined"}, "candidates": candidates}
                                   for ticker, candidates in [("AAA", a), ("BBB", b)]]}
        us_batch.initialize(self.db, ["BBB", "AAA", "aaa"], manifest["start"], manifest["end"],
                            [self.cache], manifests=[manifest], simulate_model=True)

    def test_shared_budgets_and_duplicate_snapshot_resume(self):
        source = self.snapshot("first", "0.50")
        alias = self.snapshot("mirror", "0.50", write=False)
        second = self.snapshot("second", "0.20")
        self.initialize([source, source, second], [alias])
        self.assertEqual(us_batch.run(self.db, max_jobs=1)["jobs_completed"], {"discovery": 1})
        self.initialize([source, source, second], [alias])
        paused = us_batch.run(self.db, total_model_calls=1, total_model_tokens=1)
        self.assertEqual(paused["jobs_completed"], {"discovery": 1, "document": 2})
        self.assertEqual(paused["stop_reason"], "model_token_budget")
        report = us_batch.report(self.db)
        self.assertEqual(report["summary"]["occurrences"], 3)
        self.assertEqual(report["summary"]["model_jobs"], {"pending": 2})
        self.assertIn(source["url"], [d["result"]["evidence_url"] for d in report["documents"]])
        first = us_batch.run(self.db, total_model_tokens=5000)
        self.assertEqual(first["jobs_completed"], {"model": 1})
        self.assertEqual(first["stop_reason"], "model_call_budget")
        second = us_batch.run(self.db, total_model_calls=2)
        self.assertEqual(second["jobs_completed"], {"model": 1})
        self.assertEqual(us_batch.run(self.db)["jobs_completed"], {})
        summary = us_batch.report(self.db)["summary"]
        self.assertEqual(summary["model_budget"]["reserved_or_spent_calls"], 2)
        self.assertEqual(summary["model_budget"]["reserved_or_spent_tokens"], sum(summary["simulated_usage"].values()))

    def test_live_client_attributes_one_document_to_both_batch_tickers(self):
        from d2d.ai.client import EnvHttpClient, ModelResponse
        from d2d.ai.usage import report
        ledger = self.root / "usage.sqlite"
        client = EnvHttpClient("https://api.openai.com/v1/chat/completions", "dummy", "gpt-4.1-mini", usage_db=ledger)
        primary = self.snapshot("first", "0.50")
        mirror = self.snapshot("mirror", "0.50", write=False)
        manifest = {"mode": "replay", "start": "2026-06-01", "end": "2026-06-30",
                    "securities": [{"ticker": ticker, "sec": {"status": "examined"}, "candidates": [source]}
                                   for ticker, source in [("AAA", primary), ("BBB", mirror)]]}
        us_batch.initialize(self.db, ["AAA", "BBB"], manifest["start"], manifest["end"], [self.cache],
                            manifests=[manifest], live_model_id=client.model_id)
        response = ModelResponse(text="{}", model_id=client.model_id, finish_reason="stop",
                                 usage_known=True, input_tokens=45, output_tokens=3)
        with patch.object(client, "_send", return_value=response) as send:
            us_batch.run(self.db, total_model_calls=2, total_model_tokens=10000, model_client=client)
            us_batch.run(self.db, model_client=client)
            send.assert_called_once()
        item, = report(ledger, group="events")["rows"]
        self.assertEqual((item["task"], item["task_id"], item["tickers"], item["document_id"]),
                         ("us-batch", str(self.db.resolve()), ["AAA", "BBB"], primary["sha256"]))
        self.assertEqual(item["id"], response.usage_event_id)

    def test_interrupted_request_retains_reservation_without_resend(self):
        self.initialize([self.snapshot("first", "0.50")], [])
        with patch.object(us_batch, "_fixture_model", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                us_batch.run(self.db, total_model_calls=1, total_model_tokens=5000)
        self.assertEqual(us_batch.report(self.db)["summary"]["model_jobs"], {"in_flight": 1})
        with patch.object(us_batch, "_fixture_model") as call:
            self.assertEqual(us_batch.run(self.db, total_model_calls=2)["jobs_completed"], {})
            call.assert_not_called()
        report = us_batch.report(self.db)
        summary = report["summary"]
        self.assertEqual(summary["model_jobs"], {"uncertain": 1})
        self.assertEqual(summary["model_budget"]["reserved_or_spent_calls"], 1)
        self.assertGreaterEqual(summary["model_budget"]["reserved_or_spent_tokens"], 512)
        uncertain = [entry for entry in report["audit"]["entries"] if entry["action"] == "model_uncertain"]
        self.assertEqual([entry["reason"] for entry in uncertain], ["interrupted_before_result_commit"])

    def test_snapshot_fallback_and_source_gap_are_independently_audited(self):
        fallback = self.root / "fallback"
        fallback.mkdir()
        primary_writer = Fetcher(self.cache, Recorder("test"), mode="replay")
        fallback_writer = Fetcher(fallback, Recorder("test"), mode="replay")
        mapping = {"0": {"ticker": "AAA", "cik_str": 1}, "1": {"ticker": "BBB", "cik_str": 2}}
        for writer in (primary_writer, fallback_writer):
            writer._write_cache(TICKER_MAP_URL, json.dumps(mapping).encode(), 200, "application/json")
        body, _ = primary_writer._paths(TICKER_MAP_URL)
        body.write_bytes(b"corrupted")
        url = SUBMISSIONS_URL.format(cik=1)
        primary_writer._write_cache(url, b'{"filings":[]}', 200, "application/json")
        recent = {"form": ["10-Q"], "filingDate": ["2026-05-05"],
                  "accessionNumber": ["0000000001-26-000001"], "primaryDocument": ["abc.htm"]}
        fallback_writer._write_cache(url, json.dumps({"filings": {"recent": recent}}).encode(),
                                     200, "application/json")
        us_batch.initialize(self.db, ["AAA", "BBB"], "2026-06-01", "2026-06-30", [self.cache, fallback])
        self.assertEqual(us_batch.run(self.db)["jobs_completed"], {"discovery": 2})
        report = us_batch.report(self.db)
        self.assertEqual(report["audit"]["status"], "verified")
        self.assertEqual(report["summary"]["discovery_outcomes"],
                         {"no_candidate_in_examined_scope": 1, "source_gap": 1})
        decisions = report["coverage"][0]["recovery_decisions"]
        self.assertEqual([(d["cache_slot"], d["action"], d["reason"]) for d in decisions], [
            (1, "try_next_approved_cache", "snapshot_pin_invalid"), (2, "selected", None),
            (1, "try_next_approved_cache", "index_payload_invalid"), (2, "selected", None)])

    def test_audit_detects_tampering(self):
        self.initialize([], [])
        us_batch.run(self.db)
        with closing(sqlite3.connect(self.db)) as db, db:
            with self.assertRaisesRegex(sqlite3.IntegrityError, "append-only"):
                db.execute("UPDATE batch_audit SET payload='{}' WHERE seq=1")
            db.execute("DROP TRIGGER audit_no_update")
            db.execute("UPDATE batch_audit SET payload='{}' WHERE seq=1")
        with self.assertRaisesRegex(ValueError, "invalid batch audit chain"):
            us_batch.report(self.db)

    def test_audit_rejects_unlogged_result_changes(self):
        self.initialize([], [])
        us_batch.run(self.db)
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("UPDATE discovery SET result='{}' WHERE ticker='AAA'")
        with self.assertRaisesRegex(ValueError, "discovery results do not match"):
            us_batch.report(self.db)

    def test_fixture_timeout_keeps_reservation_and_continues_with_next_document(self):
        self.initialize([self.snapshot("first", "0.50"), self.snapshot("second", "0.20")], [])
        original = us_batch._fixture_model
        with patch.object(us_batch, "_fixture_model",
                          side_effect=[TimeoutError("fixture timeout"),
                                       {"input_tokens": 10, "output_tokens": 2,
                                        "usage_basis": "simulated", "schema_ok": True}]):
            self.assertEqual(us_batch.run(self.db, total_model_calls=2, total_model_tokens=5000)
                             ["jobs_completed"]["model"], 2)
        with patch.object(us_batch, "_fixture_model", wraps=original) as call:
            us_batch.run(self.db, total_model_calls=3)
            call.assert_not_called()
        report = us_batch.report(self.db)
        self.assertEqual(report["summary"]["model_jobs"], {"done": 1, "uncertain": 1})
        uncertainty = [entry for entry in report["audit"]["entries"] if entry["action"] == "model_uncertain"]
        self.assertEqual([entry["reason"] for entry in uncertainty], ["TimeoutError"])

    def test_missing_snapshot_stays_visible_and_can_be_restored(self):
        candidate = self.snapshot("missing", "0.50", write=False)
        self.initialize([candidate], [])
        us_batch.run(self.db)
        self.snapshot("missing", "0.50")
        self.assertEqual(us_batch.run(self.db)["jobs_completed"], {})
        self.assertEqual(us_batch.report(self.db)["summary"]["document_jobs"], {"snapshot_unavailable": 1})
        self.assertEqual(us_batch.run(self.db, retry_snapshots=True)["jobs_completed"], {"document": 1})
        self.assertEqual(us_batch.report(self.db)["summary"]["document_jobs"], {"done": 1})

    def test_time_slice_and_exclusive_writer(self):
        self.initialize([], [])
        work = us_batch.run(self.db, max_seconds=1e-12)
        self.assertEqual(work["stop_reason"], "time_limit")
        self.assertEqual(work["jobs_completed"], {})
        with us_batch._connect(self.db, writer=True):
            with self.assertRaisesRegex(ValueError, "another worker"):
                us_batch.run(self.db)
            self.assertEqual(us_batch.report(self.db)["summary"]["sec_status"], {"pending": 2})

    def test_table_references_survive_sorted_json_roundtrip(self):
        source = {"table_id": "t1", "row_id": "r2"}
        bundle = {"system": "system", "user": "user",
                  "sources": [(source, {"text": "Dividends"}, ({}, {}))]}
        result = us_batch._fixture_model(json.loads(json.dumps(bundle, sort_keys=True)), 1)
        self.assertTrue(result["schema_ok"])
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["events"][0]["source"], source)
