import json
import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from d2d.us_store import connect, import_batch
from d2d.us_t1 import build_report, default_target_day


class USOperationalBusinessDateReportTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.database = Path(directory.name) / "events.sqlite"
        self.day = date(2026, 12, 3)
        self.first = "2026-11-17T13:00:00.000000+00:00"
        self.second = "2026-12-04T13:00:00.000000+00:00"

    def test_default_target_day_uses_previous_completed_session(self):
        from d2d.contract import is_business_day
        # Monday 2026-12-07 -> prior Friday; Sunday -> the same Friday.
        self.assertEqual(default_target_day(today=date(2026, 12, 7)), date(2026, 12, 4))
        self.assertEqual(default_target_day(today=date(2026, 12, 6)), date(2026, 12, 4))
        # New Year's Day 2026 is a Thursday holiday; the prior session is Wed 2025-12-31.
        self.assertEqual(default_target_day(today=date(2026, 1, 2)), date(2025, 12, 31))
        self.assertTrue(is_business_day(default_target_day(today=date(2026, 12, 7))))

    def intake(self, cursor, observed_at, *, previous=None, role="official", **terms):
        row = {
            "source_event_id": "distribution-1", "security_id": "XNYS:EXAMPLE:COMMON",
            "mic": "XNYS", "share_class": "COMMON", "state": "announced", "published_at": self.first,
            "record_date": "2026-12-03", "ex_date": "2026-12-03", "pay_date": "2026-12-23",
            "amount": "0.25", "currency": "USD", "component": "regular",
            "document": {"url": "https://example.com/dividend", "text": "Example declaration",
                         "retain_until": "2027-01-01T00:00:00+00:00"},
            **terms,
        }
        batch = {"source_id": role, "role": role, "authorization_ref": "test",
                 "cursor": cursor, "previous_cursor": previous, "events": [row]}
        with patch("d2d.us_store._now", return_value=observed_at), connect(self.database) as db:
            return import_batch(db, batch)

    def report(self, *, cutoff=None, source="official"):
        return build_report(self.database, source, self.day, as_of=cutoff or self.second, operational=True)

    def test_earlier_disclosure_preserves_separate_ex_and_payment_dates(self):
        self.intake("one", self.first)
        report = self.report()
        self.assertEqual([(row["date_role"], row["status"]) for row in report["due"]],
                         [("ex_date", "source_reported_date")])
        self.assertEqual([(row["date_role"], row["business_date"]) for row in report["watchlist"]],
                         [("pay_date", "2026-12-23")])
        self.assertEqual(report["due"][0]["source_url"], "https://example.com/dividend")
        json.dumps(report)

    def test_amendment_uses_latest_version_and_retains_prior_date(self):
        self.intake("one", self.first)
        self.intake("two", self.second, previous="one", published_at=self.second, ex_date="2026-12-04")
        report = self.report()
        self.assertEqual(report["due"], [])
        self.assertEqual(report["changes"][0]["before"]["ex_date"], "2026-12-03")
        earlier = self.report(cutoff="2026-12-03T22:00:00+00:00")
        self.assertEqual(earlier["due"][0]["version"], 1)

    def test_new_announcements_use_the_market_date_and_keep_the_original_version(self):
        announced_at = "2026-12-04T02:00:00.000000+00:00"
        self.intake("one", announced_at, published_at=announced_at, ex_date="2026-12-10")
        self.intake("two", self.second, previous="one", published_at=self.second, ex_date="2026-12-11")
        report = self.report()
        original, = report["announced"]
        self.assertEqual((report["coverage"], original["ex_date"], original["current_version"]),
                         ("not_established", "2026-12-10", 2))
        self.assertEqual(report["due"], [])
        self.assertIn("2026-12-11", [row["business_date"] for row in report["watchlist"]])

    def test_cancellation_excludes_due_and_records_change(self):
        self.intake("one", self.first)
        self.intake("two", self.second, previous="one", published_at=self.second, state="cancelled")
        report = self.report()
        self.assertFalse(report["due"] or report["watchlist"])
        self.assertEqual(report["changes"][0]["change"], "cancelled")

    def test_unresolved_revision_conflict_goes_to_review(self):
        self.intake("one", self.first)
        self.intake("two", self.second, previous="one", ex_date="2026-12-04")
        report = self.report()
        self.assertEqual(report["due"], [])
        self.assertEqual(report["review"][0]["reason"], "revision_conflict")

    def test_vendor_and_missing_database_are_rejected(self):
        self.intake("one", self.first, role="vendor")
        with self.assertRaisesRegex(ValueError, "official source"):
            self.report(source="vendor")
        missing = self.database.with_name("missing.sqlite")
        with self.assertRaises(sqlite3.OperationalError):
            build_report(missing, "official", self.day)
        self.assertFalse(missing.exists())


if __name__ == "__main__":
    unittest.main()
