import json
import tempfile
import unittest
from pathlib import Path
from d2d import ledger


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.conn = ledger.connect(self.root / "ledger.sqlite")
        self.blobs = self.root / "blobs"
        ledger.run_start(self.conn, "run1", {"test": True})

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def _ingest(self, run_id, fields, observed_at, method="rule+llm_confirmed", quote="q", value_doc="d"):
        docs = [{"url": f"https://www.sec.gov/{value_doc}.htm", "form": "8-K", "filed": observed_at[:10],
                 "accession": "0001-26-000001", "items": "2.01", "text": f"text {value_doc} {json.dumps(fields)}"}]
        docs_by_url = ledger.save_documents(self.conn, self.blobs, docs)
        evidence = [{"field": f, "url": docs[0]["url"], "quote": quote, "extractor": method} for f in fields]
        return ledger.record_event(self.conn, run_id, "WDC|2025-02-21", "WDC", "SPIN_OFF", "2025-02-21",
                                   "announcement_date", fields, evidence, observed_at=observed_at,
                                   docs_by_url=docs_by_url, model_used="gpt-4.1-mini")

    def test_versioning_and_as_of(self):
        r1 = self._ingest("run1", {"parent_ticker": "WDC", "completion_date": "2025-02-21"}, "2025-02-01T00:00:00+00:00")
        self.assertEqual(r1["version"], 1)
        r2 = self._ingest("run2", {"parent_ticker": "WDC", "completion_date": "2025-02-28"}, "2025-02-20T00:00:00+00:00")
        self.assertEqual(r2["version"], 2)
        self.assertTrue(any(c["change_type"] == "field.updated" and c["field"] == "completion_date" for c in r2["changes"]))
        state = ledger.current_state(self.conn)["WDC|2025-02-21"]
        self.assertEqual(state["fields"]["completion_date"], "2025-02-28")
        old = ledger.as_of(self.conn, "2025-02-10T00:00:00+00:00")["WDC|2025-02-21"]["fields"]
        self.assertEqual(old["completion_date"], "2025-02-21")
        # observations are append-only: 4 active observations (2 fields x 2 runs)
        n = self.conn.execute("SELECT count(*) FROM observations WHERE event_key='WDC|2025-02-21'").fetchone()[0]
        self.assertEqual(n, 4)

    def test_lower_authority_cannot_override(self):
        self._ingest("run1", {"parent_ticker": "WDC"}, "2025-02-01T00:00:00+00:00", method="rule+llm_confirmed")
        r = self._ingest("run2", {"parent_ticker": "WDCX"}, "2025-02-02T00:00:00+00:00", method="rule")
        self.assertEqual(r["fields"]["parent_ticker"], "WDC")
        self.assertGreaterEqual(len(r["conflicts"]), 1)
        cf = self.conn.execute("SELECT * FROM conflicts WHERE event_key='WDC|2025-02-21'").fetchall()
        self.assertEqual(len(cf), 1)
        self.assertEqual(cf[0]["kept_value"], "WDC")

    def test_idempotent_same_run(self):
        f = {"parent_ticker": "WDC"}
        self._ingest("run1", f, "2025-02-01T00:00:00+00:00")
        r = self._ingest("run1", f, "2025-02-01T00:00:00+00:00")
        self.assertEqual(r["version"], 1)  # same run + same observation -> idempotent, no new version
        n = self.conn.execute("SELECT count(*) FROM observations WHERE event_key='WDC|2025-02-21'").fetchone()[0]
        self.assertEqual(n, 1)

    def test_change_log(self):
        self._ingest("run1", {"parent_ticker": "WDC"}, "2025-02-01T00:00:00+00:00")
        self._ingest("run2", {"parent_ticker": "WDC", "completion_date": "2025-02-21"}, "2025-02-02T00:00:00+00:00")
        log = ledger.change_log(self.conn)
        types = [c["change_type"] for c in log]
        self.assertIn("event.created", types)
        self.assertIn("field.added", types)
        self.assertTrue(any(c["field"] == "completion_date" for c in log))


if __name__ == "__main__":
    unittest.main()
