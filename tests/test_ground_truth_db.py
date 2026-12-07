import json
import unittest
from pathlib import Path

from d2d.ground_truth_db import (connect, counts, import_event, import_events,
                                 sign_event, signoff_state, what_happened)


def _dividend(ticker="AAPL", **kw):
    record = {
        "ticker": ticker, "family": "CASH_DIVIDEND", "event_id": f"{ticker.lower()}-div-1",
        "dates": {"announcement_date": "2026-11-02", "record_date": "2026-11-12",
                  "payment_date": "2026-11-16"},
        "terms": {"amount_per_share": "0.27", "currency": "USD"},
        "source": {"source_url": "https://example.com/a", "observed_on": "2026-11-03T00:00:00Z"},
    }
    record.update(kw)
    return record


class GroundTruthDbTest(unittest.TestCase):
    def setUp(self):
        self.db = connect(":memory:")

    def tearDown(self):
        self.db.close()

    def test_import_is_idempotent(self):
        rec = _dividend()
        self.assertEqual(import_event(self.db, rec), rec["event_id"])
        self.assertEqual(import_event(self.db, rec), rec["event_id"])  # no duplicate
        c = counts(self.db)
        self.assertEqual(c["events"], 1)
        self.assertEqual(c["event_versions"], 1)
        self.assertEqual(c["documents"], 1)

    def test_unknown_component_and_currency_are_null_not_defaulted(self):
        rec = _dividend()
        rec["terms"] = {"amount_per_share": "0.27"}  # no currency; no component
        import_event(self.db, rec)
        row = what_happened(self.db, ticker="AAPL")[0]
        self.assertIsNone(row["component"])            # not defaulted to regular
        self.assertNotIn("currency", row["terms"])     # not defaulted to USD
        self.assertEqual(row["terms"]["amount_per_share"], "0.27")

    def test_split_component_derived_from_ratio(self):
        rec = {"ticker": "NVDA", "family": "STOCK_SPLIT", "event_id": "nvda-split",
               "dates": {"effective_date": "2024-06-10"},
               "terms": {"new_per_old": {"new": 10, "old": 1}},
               "source": {"source_url": "https://example.com/s"}}
        import_event(self.db, rec)
        row = what_happened(self.db, ticker="NVDA")[0]
        self.assertEqual(row["component"], "forward")

    def test_merger_maps_coarse_family(self):
        rec = {"ticker": "MSFT", "family": "CASH_MERGER", "event_id": "msft-m",
               "dates": {"completion_date": "2023-10-13"},
               "terms": {"acquirer_ticker": "MSFT", "target_ticker": "ATVI"},
               "source": {"source_url": "https://example.com/m"}}
        import_event(self.db, rec)
        row = what_happened(self.db, family="MERGER")[0]
        self.assertEqual(row["component"], None)

    def test_import_events_reports_new_count(self):
        self.assertEqual(import_events(self.db, [_dividend("AAPL"), _dividend("MSFT")]), 2)
        self.assertEqual(import_events(self.db, [_dividend("AAPL")]), 0)  # already there

    def test_signoff_validates_and_goes_stale_on_term_change(self):
        rec = _dividend()
        import_event(self.db, rec)
        # A malformed hash and an unknown event are both rejected.
        with self.assertRaises(ValueError):
            sign_event(self.db, rec["event_id"], "alice", "not-a-hash")
        with self.assertRaises(ValueError):
            sign_event(self.db, "no-such-event", "alice", "a" * 64)
        # A valid signoff binds to the current version.
        sign_event(self.db, rec["event_id"], "alice", "a" * 64,
                   citations=[{"field": "amount_per_share", "quote": "0.27"}])
        self.assertEqual(signoff_state(self.db, rec["event_id"]), "signed")
        # Changing the terms makes the old signoff stale, not signed.
        self.db.execute("UPDATE event_versions SET terms=? WHERE event_id=?",
                        (json.dumps({"amount_per_share": "999.00"}), rec["event_id"]))
        self.db.commit()
        self.assertEqual(signoff_state(self.db, rec["event_id"]), "stale")

    def test_signoff_requires_roster(self):
        rec = _dividend()
        import_event(self.db, rec)
        roster = Path("/tmp/roster-test.json")
        roster.write_text(json.dumps(["bob"]))
        with self.assertRaises(ValueError):
            sign_event(self.db, rec["event_id"], "alice", "a" * 64, roster_path=roster)


if __name__ == "__main__":
    unittest.main()
