import json
import unittest
from pathlib import Path

from d2d.ground_truth_db import (add_field_evidence, bind_claim, connect, counts,
                                 coverage_state, create_benchmark_task,
                                 expected_verdict, field_evidence_for,
                                 freeze_release, import_event, import_events,
                                 refresh_unsigned_candidates, release_checksum, score_benchmark, sign_coverage,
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

    def test_refresh_preserves_history_and_leaves_reviewed_records_untouched(self):
        record = {"ticker": "AAA", "family": "CASH_MERGER", "event_id": "aaa-2026",
                  "dates": {"completion_date": "2026-01-01"}, "terms": {}}
        import_events(self.db, [record])
        updated = {**record, "dates": {"disclosure_date": "2026-04-01"},
                   "terms": {"transaction_status": "pending"}}
        self.assertEqual(refresh_unsigned_candidates(self.db, [updated]), 1)
        self.assertEqual(refresh_unsigned_candidates(self.db, [updated]), 0)
        head = what_happened(self.db, ticker="AAA")[0]
        self.assertEqual((head["version"], head["status"]), (2, "pending"))
        self.assertNotIn("completion_date", head["dates"])
        old = self.db.execute("SELECT dates FROM event_versions WHERE event_id=? AND version=1",
                              (record["event_id"],)).fetchone()
        self.assertEqual(json.loads(old["dates"])["completion_date"], "2026-01-01")
        sign_event(self.db, record["event_id"], "reviewer", "a" * 64)
        self.assertEqual(refresh_unsigned_candidates(self.db, [record]), 0)
        self.assertEqual(what_happened(self.db, ticker="AAA")[0]["version"], 2)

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

    def test_coverage_signoff_requires_sources_and_gaps(self):
        self.db.execute("INSERT OR IGNORE INTO securities (id, ticker) VALUES ('US:AAPL:COMMON', 'AAPL')")
        self.db.execute("INSERT OR IGNORE INTO securities (id, ticker) VALUES ('US:MSFT:COMMON', 'MSFT')")
        args = dict(security_id="US:AAPL:COMMON", family="CASH_DIVIDEND",
                    date_role="announcement_date", window_start="2025-12-01",
                    window_end="2026-11-30", reviewer="alice")
        # A "checked" status without sources is rejected.
        with self.assertRaises(ValueError):
            sign_coverage(self.db, status="checked_no_event", **args)
        # checked_with_gaps needs gaps; checked_no_event must have none.
        with self.assertRaises(ValueError):
            sign_coverage(self.db, status="checked_with_gaps",
                          checked_sources=["sec"], **args)
        with self.assertRaises(ValueError):
            sign_coverage(self.db, status="checked_no_event",
                          checked_sources=["sec"], gaps=["robots"], **args)
        # Valid full-check-no-event -> the only window-level negative.
        sign_coverage(self.db, status="checked_no_event", checked_sources=["sec"], **args)
        self.assertEqual(coverage_state(self.db, "US:AAPL:COMMON", "CASH_DIVIDEND",
                                        "2025-12-01", "2026-11-30"), "checked_no_event")
        # Unrecorded cell defaults to not_checked.
        self.assertEqual(coverage_state(self.db, "US:MSFT:COMMON", "CASH_DIVIDEND",
                                        "2025-12-01", "2026-11-30"), "not_checked")

    def test_bind_claim_verdict_is_per_claim(self):
        with self.assertRaises(ValueError):
            bind_claim(self.db, "vendor", "row1", 1, "BOGUS")
        bind_claim(self.db, "vendor", "row1", 1, "VERIFIED", event_id="e1",
                   field_differences={"amount": {"claim": "0.27", "event": "0.27"}})
        bind_claim(self.db, "vendor", "row2", 1, "BLOCKED", event_id=None)
        self.assertEqual(expected_verdict(self.db, "vendor", "row1"), "VERIFIED")
        self.assertEqual(expected_verdict(self.db, "vendor", "row2"), "BLOCKED")
        self.assertIsNone(expected_verdict(self.db, "vendor", "row3"))

    def test_field_evidence_is_pinned_and_idempotent(self):
        rec = _dividend()
        import_event(self.db, rec)
        doc_id = f"doc:{rec['event_id']}"
        add_field_evidence(self.db, rec["event_id"], 1, "amount_per_share", doc_id,
                           [0, 4], "0.27", association="regular")
        add_field_evidence(self.db, rec["event_id"], 1, "amount_per_share", doc_id,
                           [0, 4], "0.27", association="regular")  # idempotent
        rows = field_evidence_for(self.db, rec["event_id"])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["field"], "amount_per_share")
        self.assertEqual(rows[0]["quote"], "0.27")
        self.assertEqual(rows[0]["association"], "regular")

    def test_benchmark_freeze_is_reproducible(self):
        create_benchmark_task(self.db, "t1", "give_text", {"ticker": "AAPL"},
                              {"metrics": ["recall", "field_accuracy"]})
        checksum = freeze_release(self.db, "t1", 1, [{"event_id": "e1", "version": 1}], ["doc:a"])
        self.assertEqual(release_checksum(self.db, "t1", 1), checksum)
        # Freezing the same content again is stable; different content differs.
        other = freeze_release(self.db, "t1", 2, [{"event_id": "e2", "version": 1}], ["doc:b"])
        self.assertNotEqual(checksum, other)

    def test_score_benchmark_measures_recall_and_accuracy(self):
        rec = _dividend()
        import_event(self.db, rec)
        create_benchmark_task(self.db, "t1", "give_text", {"ticker": "AAPL"}, {})
        freeze_release(self.db, "t1", 1, [{"event_id": rec["event_id"], "version": 1}], [])
        sec = "US:AAPL:COMMON"
        dates = {"announcement_date": "2026-11-02", "record_date": "2026-11-12",
                 "payment_date": "2026-11-16"}
        # Perfect agent: recall 1.0, field accuracy 1.0, no extras.
        good = score_benchmark(self.db, "t1", 1, [{"security_id": sec, "family": "CASH_DIVIDEND",
                                                   "dates": dates,
                                                   "terms": {"amount_per_share": "0.27", "currency": "USD"}}])
        self.assertEqual(good["event_recall"], 1.0)
        self.assertEqual(good["field_accuracy"], 1.0)
        self.assertEqual(good["extra_events"], 0)
        # Wrong amount: field accuracy drops but recall stays 1.0.
        wrong_amt = score_benchmark(self.db, "t1", 1, [{"security_id": sec, "family": "CASH_DIVIDEND",
                                                        "dates": dates, "terms": {"amount_per_share": "9.99"}}])
        self.assertEqual(wrong_amt["event_recall"], 1.0)
        self.assertLess(wrong_amt["field_accuracy"], 1.0)
        # Missing event: recall 0 and one extra (the agent found a different event).
        missing = score_benchmark(self.db, "t1", 1, [{"security_id": "US:MSFT:COMMON",
                                                      "family": "CASH_DIVIDEND",
                                                      "dates": {"record_date": "2026-11-19"},
                                                      "terms": {}}])
        self.assertEqual(missing["event_recall"], 0.0)
        self.assertEqual(missing["extra_events"], 1)
        self.assertEqual(missing["missed_event_ids"], [rec["event_id"]])


if __name__ == "__main__":
    unittest.main()
