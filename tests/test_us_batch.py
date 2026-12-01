import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from d2d import us_batch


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

    def test_interrupted_request_retains_reservation_without_resend(self):
        self.initialize([self.snapshot("first", "0.50")], [])
        with patch.object(us_batch, "_fixture_model", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                us_batch.run(self.db, total_model_calls=1, total_model_tokens=5000)
        self.assertEqual(us_batch.report(self.db)["summary"]["model_jobs"], {"in_flight": 1})
        with patch.object(us_batch, "_fixture_model") as call:
            self.assertEqual(us_batch.run(self.db, total_model_calls=2)["jobs_completed"], {})
            call.assert_not_called()
        summary = us_batch.report(self.db)["summary"]
        self.assertEqual(summary["model_jobs"], {"uncertain": 1})
        self.assertEqual(summary["model_budget"]["reserved_or_spent_calls"], 1)
        self.assertGreaterEqual(summary["model_budget"]["reserved_or_spent_tokens"], 512)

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
