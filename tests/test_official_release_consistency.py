"""One version of one dividend must have the same release status at every formal outlet."""
from contextlib import closing
from datetime import date
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from d2d import history, us_review, us_store, us_t1
import test_us_review as review_fixture
from test_us_store import batch, event


class OfficialReleaseConsistencyTest(unittest.TestCase):
    published_day = date(2026, 11, 1)
    ex_day = date(2026, 11, 12)
    captured = "2026-11-02T12:00:00.000000+00:00"
    signed_at = "2026-11-03T12:00:00.000000+00:00"
    dispute_at = "2026-11-04T12:00:00.000000+00:00"

    def setUp(self):
        # Use the actual snapshot store, protected reviewer roster, and signing API.
        f = self.fixture = review_fixture.OfficialReviewTest()
        self.addCleanup(f.doCleanups)
        with patch.object(us_review, "_now", return_value=self.captured), \
                patch("d2d.net.now_iso", return_value=self.captured):
            f.setUp()
        self.database = f.cache.parent / "events.sqlite"

    def sign(self):
        with patch.object(us_store, "_now", return_value=self.captured), \
                patch.object(us_review, "_now", return_value=self.signed_at):
            return us_review.sign_discovery(self.fixture.db, self.fixture.signoff(), self.fixture.cache)

    def report(self, day, cutoff):
        return us_t1.build_report(self.database, "official", day, as_of=cutoff)

    def history_ids(self, cutoff):
        with closing(history.signed_view(self.database, cutoff)) as mem:
            return {json.loads(row["event_id"])[1] for row in history.query(mem)}

    def export_snapshot(self, cutoff):
        result = subprocess.run(
            [sys.executable, str(Path(__file__).resolve().parents[1] / "cli.py"),
             "us-event-export", "--database", str(self.database), "--source", "official",
             "--as-of", cutoff], capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def assert_channels(self, expected, cutoff):
        with self.subTest(channel="us-event-export", cutoff=cutoff):
            snapshot = self.export_snapshot(cutoff)
            self.assertEqual(snapshot["snapshot_mode"], "replace_source")
            rows = snapshot["events"]
            self.assertEqual(snapshot["released_count"], len(rows))
            for row in rows:
                self.assertEqual(row["source_url"], self.fixture.primary["url"])
                self.assertEqual(row["document_sha256"], self.fixture.primary["sha256"])
                self.assertTrue(row["evidence"])
            self.assertEqual({(r["source_id"], r["source_event_id"], r["version"]) for r in rows},
                             {("official", key, 1) for key in expected})
        with self.subTest(channel="history", cutoff=cutoff):
            self.assertEqual(self.history_ids(cutoff), expected)
        for section, day in (("announced", self.published_day), ("due", self.ex_day),
                             ("watchlist", self.published_day)):
            with self.subTest(channel=section, cutoff=cutoff):
                rows = self.report(day, cutoff)[section]
                self.assertEqual({r["source_event_id"] for r in rows}, expected)

    def test_unsigned_official_feed_with_and_without_document_is_not_publishable(self):
        f = self.fixture
        doc = {"url": f.primary["url"], "sha256": f.primary["sha256"],
               "retain_until": "2099-01-01T00:00:00Z"}
        with patch.object(us_store, "_now", return_value=self.captured):
            us_store.import_batch(f.db, batch("official", [event("no-document"), event("no-signoff", document=doc)]))
        self.assert_channels(set(), self.dispute_at)

    def test_signed_components_are_eligible_only_after_the_signoff_is_known(self):
        self.sign()
        self.assert_channels(set(), self.captured)
        self.assert_channels({"reg", "special"}, self.signed_at)

    def test_signed_terms_without_their_attached_original_are_withheld(self):
        self.sign()
        db = self.fixture.db
        # A damaged migrated record retains its signature and field quotes but lost its document.
        # The other component still has its own link to the original declaration.
        with db:
            db.execute("""UPDATE event_version SET document_id=NULL WHERE event_id=(
                          SELECT id FROM event WHERE source_event_id='reg')""")
        self.assert_channels({"special"}, self.signed_at)

    def test_changed_stored_amount_cannot_use_original_signoff_to_release(self):
        self.sign()
        # Simulate an inconsistent migration. The located official text and signed
        # field quote still say 0.27. The stored amount must not escape as 9.99.
        with self.fixture.db as db:
            db.execute("""UPDATE event_version SET payload=json_set(payload,'$.amount','9.99')
                          WHERE event_id=(SELECT id FROM event WHERE source_event_id='reg')""")
        self.assert_channels({"special"}, self.signed_at)

    def test_signed_declaration_without_verifiable_snapshot_bytes_is_withheld(self):
        self.sign()
        # Corrupt every retained copy in this private temporary store, including any
        # immutable versions and the mirror, leaving URLs, receipts and signatures intact.
        originals = list(self.fixture.cache.parent.rglob("*.body"))
        self.assertTrue(originals)
        for original in originals:
            original.write_bytes(b"This is not the original announcement.")
        self.assert_channels(set(), self.signed_at)

    def test_unsigned_correction_does_not_fall_back_to_previously_signed_terms(self):
        self.sign()
        db = self.fixture.db
        cursor = db.execute("SELECT cursor FROM source WHERE id='official'").fetchone()[0]
        with patch.object(us_store, "_now", return_value=self.dispute_at):
            us_store.import_batch(db, batch("official", [event("reg", ex_date="2026-11-13",
                                             published_at="2026-11-04T09:00:00Z")], cursor, "later"))
        self.assert_channels({"special"}, self.dispute_at)
        self.assertEqual(self.report(self.ex_day, self.dispute_at)["changes"], [])

    def test_signed_head_cannot_release_an_unsigned_predecessors_terms(self):
        # A raw-feed version with an unsupported amount and date precedes the
        # authentic signed declaration for the same source event.
        with patch.object(us_store, "_now", return_value=self.captured):
            us_store.import_batch(self.fixture.db, batch("official", [
                event("reg", published_at="2026-10-21T13:00:00Z", ex_date="2026-11-10",
                      amount="0.98765")]))
        self.sign()
        self.assertEqual(self.history_ids(self.signed_at), {"reg", "special"})
        old_day = date(2026, 10, 21)
        self.assertEqual(self.report(old_day, self.signed_at)["announced"], [])
        affected_day = date(2026, 11, 10)
        changes = self.report(affected_day, self.signed_at)["changes"]
        self.assertNotIn("0.98765", json.dumps(changes))

    def test_signed_cancellation_withdraws_only_the_regular_payment(self):
        self.sign()
        f = self.fixture
        url = "https://www.sec.gov/fixture-regular-cancellation"
        text = ("Example common stock. The regular gross per share dividend originally due on "
                "ex-dividend 2026-11-12, record 2026-11-12 and payment 2026-11-16 "
                "was cancelled on 2026-11-04. The special dividend is unchanged.")
        raw = f"<p>{text}</p>".encode()
        with patch.object(us_review, "_now", return_value=self.dispute_at), \
                patch("d2d.net.now_iso", return_value=self.dispute_at):
            meta = f.fetcher._write_cache(url, raw, 200, "text/html")
            us_review.enqueue_discovery(f.db, {"securities": [{"ticker": "EXM", "candidates": [
                {"url": url, "source_type": "REGULATOR", "sha256": meta["sha256"]}]}]})
        candidate = next(r for r in us_review.list_candidates(f.db)["candidates"] if r["url"] == url)
        document = us_review.read_document(f.db, candidate["id"], f.cache)
        fields = {"state": "was cancelled", "security_id": "Example common stock",
                  "component": "regular", "published_at": "2026-11-04",
                  "ex_date": "ex-dividend 2026-11-12", "record_date": "record 2026-11-12",
                  "pay_date": "payment 2026-11-16"}
        evidence = {field: {"quote": quote, "span": [document["text"].index(quote),
                                         document["text"].index(quote) + len(quote)]}
                    for field, quote in fields.items()}
        cancelled = event("reg", state="cancelled", published_at="2026-11-04T09:00:00Z")
        for field in ("amount", "currency"):
            del cancelled[field]
        signoff = f.signoff()
        signoff["submission_id"] = "sign-regular-cancellation"
        signoff["decisions"][0].update(candidate_id=candidate["id"], mirror_ids=[],
                                       parser_version=document["parser_version"],
                                       events=[{"event": cancelled, "evidence": evidence}])
        with patch.object(us_store, "_now", return_value=self.dispute_at), \
                patch.object(us_review, "_now", return_value=self.dispute_at):
            us_review.sign_discovery(f.db, signoff, f.cache)
        report = self.report(self.ex_day, self.dispute_at)
        self.assertEqual([(r["source_event_id"], r["change"]) for r in report["changes"]],
                         [("reg", "cancelled")])
        self.assertEqual([r["source_event_id"] for r in report["due"]], ["special"])
        self.assertEqual(self.history_ids(self.dispute_at), {"special"})
        with closing(history.signed_view(self.database, self.dispute_at)) as db:
            rows = history.query(db, include_withdrawn=True)
            self.assertEqual({(json.loads(r["event_id"])[1], r["state"]) for r in rows},
                             {("reg", "withdrawn"), ("special", "active")})
        self.assertEqual({(r["source_event_id"], r["version"], r["state"])
                          for r in self.export_snapshot(self.dispute_at)["events"]},
                         {("reg", 2, "cancelled"), ("special", 1, "announced")})

    def test_revision_conflict_holds_only_the_affected_component_when_known(self):
        self.sign()
        db = self.fixture.db
        head = db.execute("SELECT cursor FROM source WHERE id='official'").fetchone()[0]
        with patch.object(us_store, "_now", return_value=self.dispute_at):
            inserted = us_store.import_batch(db, batch("official", [event("reg", amount="0.28")],
                                                       head, "conflicting-terms"))
        self.assertEqual(inserted["revision_conflicts_added"], 1)
        self.assert_channels({"reg", "special"}, self.signed_at)
        self.assert_channels({"special"}, self.dispute_at)
        self.assertEqual(self.export_snapshot(self.dispute_at)["withheld_count"], 1)
        review = self.report(self.ex_day, self.dispute_at)["review"]
        self.assertEqual([(r["source_event_id"], r["reason"]) for r in review],
                         [("reg", "revision_conflict")])
        self.assertEqual(review[0]["action"], "human_review")
        self.assertTrue(review[0]["conflict_ids"])
        self.assertFalse(self.report(self.ex_day, self.signed_at)["review"])


if __name__ == "__main__":
    unittest.main()
