import hashlib
import unittest
from unittest.mock import patch

from d2d import us_store


def event(key, **changes):
    return {
        "source_event_id": key, "security_id": "SECURITY-1", "mic": "XNAS",
        "share_class": "common", "published_at": "2026-11-01T13:00:00Z",
        "state": "announced", "component": "regular", "amount_basis": "gross_per_share",
        "amount": "0.270", "currency": "USD",
        "ex_date": "2026-11-12", "record_date": "2026-11-12",
        "pay_date": "2026-11-16", **changes,
    }


def batch(role, rows, previous=None, cursor="1"):
    return {"source_id": role, "role": role, "authorization_ref": "fixture",
            "previous_cursor": previous, "cursor": cursor, "events": rows}


class USStoreTest(unittest.TestCase):
    def setUp(self):
        ctx = us_store.connect(":memory:")
        self.db = ctx.__enter__()
        self.addCleanup(ctx.__exit__, None, None, None)

    def ingest(self, role, rows, previous=None, cursor="1"):
        return us_store.import_batch(self.db, batch(role, rows, previous, cursor))

    def reconcile(self, **kwargs):
        return us_store.reconcile(self.db, "vendor", "official", **kwargs)

    def test_exact_once_and_rollback_include_cursor(self):
        self.ingest("vendor", [event("a")])
        self.assertTrue(self.ingest("vendor", [event("a")])["already_imported"])
        with self.assertRaisesRegex(ValueError, "different content"):
            self.ingest("vendor", [event("a", amount="0.28")])
        with self.assertRaisesRegex(ValueError, "positive decimal"):
            self.ingest("vendor", [event("b"), event("c", amount="bad")], "1", "2")
        self.assertEqual(self.db.execute("SELECT count(*) FROM event").fetchone()[0], 1)
        self.assertEqual(self.ingest("vendor", [event("b")], "1", "2")["versions_added"], 1)
        with self.assertRaisesRegex(ValueError, "previous_cursor"):
            self.ingest("vendor", [], "1", "3")

    def test_revision_and_cancel_are_visible_at_the_correct_observation_time(self):
        with patch.object(us_store, "_now", return_value="2026-11-02T00:00:00.000000+00:00"):
            self.ingest("vendor", [event("a")])
            self.ingest("official", [event("b", amount="0.27")])
        with patch.object(us_store, "_now", return_value="2026-11-10T00:00:00.000000+00:00"):
            self.ingest("official", [event("b", amount="0.30", published_at="2026-11-09T13:00:00Z")], "1", "2")
        with patch.object(us_store, "_now", return_value="2026-11-15T00:00:00.000000+00:00"):
            cancel = event("b", state="cancelled", published_at="2026-11-14T13:00:00Z")
            for key in ("component", "amount_basis", "record_date", "ex_date", "pay_date"):
                del cancel[key]
            self.ingest("official", [cancel], "2", "3")
        for day, status in ((5, "agreement"), (12, "field_difference"), (16, "field_difference")):
            report = self.reconcile(as_of=f"2026-11-{day:02d}T00:00:00Z")
            self.assertEqual(report["counts"], {status: 1})
        final = self.reconcile(as_of="2026-11-16T00:00:00Z")
        self.assertEqual(final["findings"][0]["official"]["state"], "cancelled")
        self.assertIn("state", final["findings"][0]["differences"])

    def test_official_disclosures_preserve_evidence_conflicts_and_amendments(self):
        def doc(name):
            return {"url": f"https://issuer.test/{name}", "text": name,
                    "retain_until": "2099-01-01T00:00:00Z"}

        with patch.object(us_store, "_now", return_value="2026-11-11T00:00:00.000000+00:00"):
            self.ingest("official", [event("b", published_at="2026-11-10T13:00:00Z",
                                           document=doc("quarterly-report"))])
        with patch.object(us_store, "_now", return_value="2026-11-12T00:00:00.000000+00:00"):
            original = event("b", amount="0.27", document=doc("original-release"))
            later_report = event("b", disclosure_kind="report", pay_date=None,
                                 published_at="2026-11-11T13:00:00Z", document=doc("brief"))
            self.assertEqual(self.ingest("official", [original], "1", "2")["versions_added"], 0)
            self.assertEqual(self.ingest("official", [later_report], "2", "3")["versions_added"], 0)

        past = us_store.event_history(self.db, "official", "b", as_of="2026-11-11T12:00:00Z")
        self.assertEqual(len(past["disclosures"]), 1)
        history = us_store.event_history(self.db, "official", "b", as_of="2026-11-13T00:00:00Z")
        self.assertEqual(history["current_version"], 1)
        self.assertTrue(history["first_public_disclosure_at"].startswith("2026-11-01"))
        self.assertEqual(history["versions"][0]["terms"]["pay_date"], "2026-11-16")
        self.assertEqual([d["kind"] for d in history["disclosures"]],
                         ["corroboration", "initial", "corroboration"])

        proposed = event("b", disclosure_kind="report", pay_date="2026-11-18",
                         published_at="2026-11-13T13:00:00Z", document=doc("inconsistent-report"))
        with patch.object(us_store, "_now", return_value="2026-11-14T00:00:00.000000+00:00"):
            self.assertEqual(self.ingest("official", [proposed], "3", "4")["revision_conflicts_added"], 1)
            self.assertEqual(self.ingest("official", [proposed], "4", "5")["revision_conflicts_added"], 0)
        conflicted = us_store.event_history(self.db, "official", "b", as_of="2026-11-14T12:00:00Z")
        self.assertTrue(conflicted["needs_review"])
        self.assertEqual(conflicted["current_version"], 1)

        with patch.object(us_store, "_now", return_value="2026-11-16T00:00:00.000000+00:00"):
            amendment = dict(proposed, disclosure_kind="amendment", document=doc("amendment"),
                             published_at="2026-11-15T13:00:00Z")
            self.assertEqual(self.ingest("official", [amendment], "5", "6")["versions_added"], 1)
        current = us_store.event_history(self.db, "official", "b", as_of="2026-11-17T00:00:00Z")
        self.assertEqual(current["current_version"], 2)
        self.assertFalse(current["needs_review"])
        self.assertEqual(current["versions"][1]["changes"],
                         {"pay_date": {"before": "2026-11-16", "after": "2026-11-18"}})
        self.assertEqual(len(current["conflicts"]), 1)

    def test_same_day_special_and_other_share_class_remain_unpaired(self):
        self.ingest("vendor", [event("a"), event("v-only", security_id="OTHER")])
        self.ingest("official", [event("b", amount="0.30"), event("special", component="special"),
                                 event("class-b", security_id="SECURITY-B", share_class="class B")])
        report = self.reconcile(as_of="2099-01-01T00:00:00Z")
        self.assertEqual(report["counts"], {"field_difference": 1, "vendor_only": 1, "official_only": 2})
        self.assertEqual(report["findings"][0]["differences"]["amount"]["official"], "0.30")

    def test_an_unknown_component_prevents_pairing_a_competing_exact_match(self):
        self.ingest("vendor", [event("a")])
        self.ingest("official", [event("b"), event("c", component="unknown")])
        report = self.reconcile(as_of="2099-01-01T00:00:00Z")
        self.assertEqual(report["counts"], {"ambiguous": 1})
        self.assertEqual(len(report["findings"][0]["official_candidates"]), 2)

    def test_conflicting_same_timestamp_cannot_undo_a_cancellation(self):
        self.ingest("vendor", [event("a")])
        self.ingest("official", [event("b", state="cancelled", source_revision=3)])
        result = self.ingest("official", [event("b", source_revision=2)], "1", "2")
        self.assertEqual((result["versions_added"], result["revision_conflicts_added"]), (0, 1))
        self.assertEqual(self.reconcile(as_of="2099-01-01T00:00:00Z")["findings"][0]["official"]["state"], "cancelled")
        self.assertEqual(len(us_store.revision_conflicts(self.db)["conflicts"]), 1)
        self.assertEqual(self.ingest("official", [event("b", source_revision=4)], "2", "3")["versions_added"], 1)

    def test_same_timestamp_without_revision_is_held_and_batch_is_replayable(self):
        self.ingest("official", [event("b", state="cancelled")])
        result = self.ingest("official", [event("b")], "1", "2")
        self.assertEqual(result["revision_conflicts_added"], 1)
        self.assertTrue(self.ingest("official", [event("b")], "1", "2")["already_imported"])
        self.assertEqual(len(us_store.revision_conflicts(self.db)["conflicts"]), 1)

    def test_retention_preview_then_purge_preserves_document_hash_and_event_link(self):
        text = " Announcement.\n"
        doc = {"url": "https://test.invalid/announcement", "text": text,
               "retain_until": "2026-11-04T00:00:00Z"}
        with patch.object(us_store, "_now", return_value="2026-11-02T00:00:00.000000+00:00"):
            self.ingest("official", [event("b", document=doc)])
        with patch.object(us_store, "_now", return_value="2026-11-05T00:00:00.000000+00:00"):
            self.assertEqual(len(us_store.purge_expired_bodies(self.db)["documents"]), 1)
            from d2d.net import Fetcher, Recorder
            from d2d.content.parse import parse_cache_key
            from pathlib import Path
            import tempfile
            with tempfile.TemporaryDirectory() as tmp:
                cache = Path(tmp)/"snapshots"
                reader = Fetcher(cache,Recorder("retention"),mode="replay")
                raw = text.encode()
                meta = reader._write_cache(doc["url"],raw,200,"text/plain",official=True)
                key = parse_cache_key(raw,meta)
                parsed = Path(tmp)/"parsed"/key[:2]/(key+".json")
                parsed.parent.mkdir(parents=True);parsed.write_text("{}")
                result=us_store.cache_retention_audit(self.db,[cache],[Path(tmp)/"parsed"])
                self.assertEqual(result["registrations_with_copies"],1)
                self.assertEqual(len(result["findings"][0]["located_copies"]),3)
                self.assertEqual(result["filesystem_deletions"],0)
            self.assertIsNotNone(self.db.execute("SELECT body FROM document_version").fetchone()[0])
            us_store.purge_expired_bodies(self.db, apply=True)
        row = self.db.execute("SELECT body,sha256 FROM document_version").fetchone()
        self.assertIsNone(row["body"])
        self.assertEqual(row["sha256"], hashlib.sha256(text.encode()).hexdigest())
        self.assertEqual(self.db.execute("SELECT document_id FROM event_version").fetchone()[0], 1)
