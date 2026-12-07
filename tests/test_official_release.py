"""Integrity and migration cases for the shared official-event release gate."""
from pathlib import Path
import json
import shutil
import unittest
from unittest.mock import patch

import test_us_review as review_fixture
from d2d import official_release, us_review


class OfficialReleaseTest(unittest.TestCase):
    def setUp(self):
        f = self.f = review_fixture.OfficialReviewTest()
        self.addCleanup(f.doCleanups)
        f.setUp()
        us_review.sign_discovery(f.db, f.signoff(), f.cache)
        self.database = f.cache.parent / "events.sqlite"

    def heads(self):
        return {row["source_event_id"]: row for row in official_release.load_release(self.database)["heads"]}

    def test_each_required_quoted_field_belongs_to_one_version(self):
        db = self.f.db
        with db:
            db.execute("""DELETE FROM discovery_review_evidence WHERE field='amount' AND event_id=(
                SELECT id FROM event WHERE source_event_id='reg')""")
        result = self.heads()
        self.assertFalse(result["reg"]["eligible"])
        self.assertIn("signed_terms_mismatch", result["reg"]["reasons"])
        self.assertTrue(result["special"]["eligible"])

    def test_legacy_snapshot_moves_require_matching_bytes_and_can_be_rebound(self):
        f = self.f
        destination = f.cache.parent / "restored" / "captures" / "official"
        destination.parent.mkdir(parents=True)
        with f.db:
            f.db.execute("DELETE FROM discovery_snapshot_location")
        self.assertTrue(self.heads()["reg"]["eligible"])  # legacy conventional cache
        shutil.move(f.cache, destination)
        self.assertIn("missing_original", self.heads()["reg"]["reasons"])
        self.assertTrue(us_review.sign_discovery(f.db, f.signoff(), destination)["already_signed"])
        location = f.db.execute("SELECT cache_root FROM discovery_snapshot_location").fetchone()[0]
        self.assertEqual(Path(location), Path("restored/captures/official"))
        self.assertTrue(self.heads()["reg"]["eligible"])
        self.assertEqual(f.db.execute("SELECT count(*) FROM discovery_signoff").fetchone()[0], 1)

    def test_expired_retention_does_not_read_archived_bytes(self):
        with self.f.db:
            self.f.db.execute("UPDATE document_version SET retain_until='2001-01-01T00:00:00.000000+00:00'")
        with patch.object(official_release, "_read_snapshot", side_effect=AssertionError("expired original read")):
            self.assertIn("original_retention_expired", self.heads()["reg"]["reasons"])

    def test_one_original_is_checked_once_for_two_components(self):
        reader = official_release._read_snapshot
        with patch.object(official_release, "_read_snapshot", wraps=reader) as reads:
            self.assertTrue(all(r["eligible"] for r in self.heads().values()))
            self.assertEqual(reads.call_count, 1)

    def test_malformed_or_tampered_quote_withholds_one_component(self):
        q = """UPDATE discovery_review_evidence SET {}=? WHERE field='amount' AND event_id=(
                       SELECT id FROM event WHERE source_event_id='reg')"""
        with self.f.db:
            self.f.db.execute(q.format("quote_sha256"), ("0"*64,))
        self.assertTrue(self.heads()["special"]["eligible"])
        self.assertIn("signed_terms_mismatch", self.heads()["reg"]["reasons"])
        with self.f.db:
            self.f.db.execute(q.format("span_start"), ("invalid integer",))
        self.assertTrue(self.heads()["special"]["eligible"])
        self.assertFalse(self.heads()["reg"]["eligible"])

    def test_release_recovers_only_an_intact_immutable_pair(self):
        from d2d import snapshots
        f = self.f
        url, sha = f.primary["url"], f.primary["sha256"]
        latest = snapshots.url_base(f.cache, url)
        archived = snapshots.version_base(latest, sha)
        snapshots.preserve(latest, latest.with_suffix(".body").read_bytes(),
                           json.loads(latest.with_suffix(".json").read_text()))
        latest.with_suffix(".body").write_bytes(b"corrupt")
        latest.with_suffix(".json").write_bytes(b"corrupt")
        self.assertTrue(self.heads()["reg"]["eligible"])
        latest.with_suffix(".body").unlink()
        self.assertTrue(self.heads()["reg"]["eligible"])
        meta = json.loads(archived.with_suffix(".json").read_text())
        archived.with_suffix(".json").write_text(json.dumps(dict(meta, url="https://other.example/test")))
        self.assertFalse(self.heads()["reg"]["eligible"])
        archived.with_suffix(".json").write_text(json.dumps(meta))
        archived.with_suffix(".body").write_bytes(b"corrupt")
        self.assertFalse(self.heads()["reg"]["eligible"])

    def test_corrupt_amount_in_current_payload_does_not_pass_signed_quote(self):
        with self.f.db:
            self.f.db.execute("""UPDATE event_version SET payload=json_set(payload,'$.amount','99.99')
                WHERE event_id=(SELECT id FROM event WHERE source_event_id='reg')""")
        self.assertIn("signed_terms_mismatch", self.heads()["reg"]["reasons"])
        self.assertTrue(self.heads()["special"]["eligible"])

    def test_renamed_source_event_id_cannot_reuse_earlier_signature(self):
        with self.f.db:
            self.f.db.execute("UPDATE event SET source_event_id='renamed' WHERE source_event_id='reg'")
        self.assertIn("signed_terms_mismatch", self.heads()["renamed"]["reasons"])
        self.assertTrue(self.heads()["special"]["eligible"])

    def test_legacy_receipts_still_require_quote_supported_amounts(self):
        with self.f.db:
            self.f.db.execute("DROP TABLE discovery_signed_event")
            self.f.db.execute("UPDATE discovery_signoff SET result=json_remove(result,'$.event_commitment')")
        self.assertTrue(self.heads()["reg"]["eligible"])
        with self.f.db:
            self.f.db.execute("""UPDATE event_version SET payload=json_set(payload,'$.amount','99.99')
                WHERE event_id=(SELECT id FROM event WHERE source_event_id='reg')""")
        self.assertIn("incomplete_or_invalid_evidence", self.heads()["reg"]["reasons"])
        self.assertTrue(self.heads()["special"]["eligible"])

    def test_malformed_payload_leaves_the_other_component_releasable(self):
        with self.f.db:
            self.f.db.execute("""UPDATE event_version SET payload='not JSON' WHERE event_id=(
                SELECT id FROM event WHERE source_event_id='reg')""")
        self.assertIn("invalid_event_payload", self.heads()["reg"]["reasons"])
        self.assertTrue(self.heads()["special"]["eligible"])

    def test_signed_vendor_and_insecure_links_cannot_break_or_enter_any_formal_view(self):
        from contextlib import closing
        from datetime import date
        from d2d import history, us_t1, us_event_export

        f = self.f
        bad_sources = ["https://dividend.stockanalysis.com./claim", "http://issuer.test/disclosure",
                       "https://service@issuer.test/disclosure"]
        for i, url in enumerate(bad_sources):
            candidate = f.candidate(url, "ISSUER")
            us_review.enqueue_discovery(f.db, {"securities": [{"ticker": "EXM", "candidates": [candidate]}]})
            cid = next(r["id"] for r in us_review.list_candidates(f.db)["candidates"] if r["url"] == url)
            submission = f.signoff()
            section = submission["decisions"][0]
            section.update(candidate_id=cid, mirror_ids=[], events=section["events"][:1])
            section["events"][0]["event"]["source_event_id"] = f"bad-source-{i}"
            submission["submission_id"] = f"mistaken-approval-{i}"
            us_review.sign_discovery(f.db, submission, f.cache)
        result = self.heads()
        for i in range(len(bad_sources)):
            self.assertIn("ineligible_official_source", result[f"bad-source-{i}"]["reasons"])
        valid = {"reg", "special"}
        with closing(history.signed_view(self.database)) as mem:
            self.assertEqual({json.loads(e["event_id"])[1] for e in history.query(mem)}, valid)
        self.assertEqual({r["source_event_id"] for r in us_t1.build_report(
            self.database, "official", date(2026,11,12))["due"]}, valid)
        self.assertEqual({r["source_event_id"] for r in us_event_export.build_export(
            self.database, "official")["events"]}, valid)
