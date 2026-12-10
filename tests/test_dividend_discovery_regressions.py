"""Offline replays of the original response bytes from the two v22 misses."""

from contextlib import closing
from dataclasses import asdict
from datetime import date
import gzip
import hashlib
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from d2d import batch_audit
from d2d.ai.client import FixtureClient
from d2d.disclosure_evidence import currency_codes
from d2d.model import SourceType
from d2d.net import Fetcher, Recorder
from d2d.research_agent import investigate
from d2d.research_resolution import passage_terms, valid_span
from d2d.research_tools import _table_candidate
from d2d.us_discovery import _candidate
from d2d.us_review import enqueue_discovery, setup
from d2d.us_store import connect


FIXTURES = Path(__file__).parent / "fixtures" / "dividend-discovery"
SNAPSHOTS = json.loads((FIXTURES / "snapshots.json").read_text())
MS_DECLARATION = (
    "The Board of Directors declared a $1.15 quarterly dividend per share payable on November 13, 2026 "
    "to common shareholders of record on October 30, 2026."
)
MS_TERMS = {
    "amount": ["1.15", "$1.15 quarterly dividend per share"],
    "record_date": ["2026-10-30", "common shareholders of record on October 30, 2026"],
    "pay_date": ["2026-11-13", "payable on November 13, 2026"],
}


def snapshot(name):
    raw = gzip.decompress((FIXTURES / f"{name}.html.gz").read_bytes())
    metadata = SNAPSHOTS[name]
    if hashlib.sha256(raw).hexdigest() != metadata["sha256"]:
        raise AssertionError(f"Fixture {name} differs from the captured response")
    return raw, metadata


class DividendDiscoveryRegressions(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.fetcher = Fetcher(self.root / "snapshots", Recorder("offline-regression"), content_parse=True)

    def load(self, name, source, step, published=None):
        raw, metadata = snapshot(name)
        url = metadata["url"]
        with patch.object(self.fetcher.robots, "check", return_value=(True, "")), patch.object(
            self.fetcher, "_network", return_value=(raw, metadata["http_status"], metadata["content_type"], "")
        ):
            return self.fetcher.fetch(url, source_type=source, step=step, published_at=published)

    def test_mastercard_numeric_dates_keep_the_complete_history_table(self):
        self.fetcher.render_js_shells = True
        challenge, _ = snapshot("mastercard-render-challenge")
        with patch("d2d.content.render.render_html", return_value=(challenge.decode(), "fixture")) as render:
            document = self.load("mastercard-history", SourceType.ISSUER, "official_ir_announcement")
        render.assert_not_called()
        self.assertEqual(document.sha256, SNAPSHOTS["mastercard-history"]["sha256"])
        candidate = _table_candidate(document, date(2026, 11, 17), date(2026, 12, 8))
        terms = {row["field"]: row["value"] for row in candidate["field_suggestions"]}
        self.assertEqual({name: terms[name] for name in ("announcement_date", "record_date", "pay_date", "distribution_amount")},
                         {"announcement_date": "2026-12-01", "record_date": "2027-01-08",
                          "pay_date": "2027-02-09", "distribution_amount": "1.00"})

    def test_mastercard_challenge_cannot_replace_the_cached_original(self):
        document = self.load("mastercard-history", SourceType.ISSUER, "official_ir_announcement")
        challenge, metadata = snapshot("mastercard-render-challenge")
        original = document.sha256, document.doc_id, document.text
        with patch("d2d.content.render.render_html", return_value=(challenge.decode(), "fixture")):
            self.assertFalse(self.fetcher._render_js_shell(document, require_dividend_data=True))
        self.assertEqual((document.sha256, document.doc_id, document.text), original)
        raw, latest = self.fetcher._read_cache(document.url)
        self.assertEqual(raw, snapshot("mastercard-history")[0])
        self.assertEqual(latest["sha256"], original[0])
        trace = self.fetcher.parse_records[-1]
        self.assertEqual(trace["rendered_sha256"], metadata["sha256"])
        self.assertEqual(trace["render_decision"], "rendered_document_unusable")
        self.assertEqual(trace["rendered_quality"], "access_challenge")

    def load_exhibit(self):
        return self.load("morgan-stanley-exhibit", SourceType.REGULATOR, "sec_exhibit_document",
                         published="2026-10-14")

    def test_morgan_stanley_sec_exhibit_passes_rule_candidate_screen(self):
        document = self.load_exhibit()
        candidate = _candidate(document)
        terms = {row["field"]: row["value"] for row in candidate["field_suggestions"]}
        self.assertEqual({name: terms[name] for name in ("distribution_amount", "record_date", "pay_date")},
                         {"distribution_amount": "1.15", "record_date": "2026-10-30", "pay_date": "2026-11-13"})
        currency = next(row for row in candidate["field_suggestions"] if row["field"] == "currency")
        self.assertEqual(currency["extractor"], "currency_symbol_derived_v1")
        self.assertFalse(currency_codes(currency["quote"]))

    def run_critic(self, model, *, target_payment_date=None, prior_candidates=()):
        report = {"start": "2026-09-30", "end": "2026-10-21", "securities": [{
            "ticker": "MS", "sec": {}, "ir": {}, "attempts": [asdict(a) for a in self.fetcher.recorder.attempts],
            "candidates": list(prior_candidates), "review_leads": [],
        }]}
        journal = self.root / f"agent-{target_payment_date}.sqlite"
        result = investigate(report, entry={}, fetchers={}, db_path=journal,
                             model=model, evidence_cache=self.fetcher.cache_dir,
                             target_payment_date=target_payment_date)
        with closing(sqlite3.connect(journal)) as db:
            history = batch_audit.read(db)
        self.assertEqual(history["status"], "verified")
        return result, history["entries"]

    def test_morgan_stanley_critic_keeps_the_pinned_version_and_queues_grounded_fields(self):
        document = self.load_exhibit()
        self.fetcher._write_cache(document.url, b"<html><body>New version</body></html>",
                                  200, "text/html", official=True)
        model = FixtureClient([dict(kind="current", passage=1, quote=MS_DECLARATION, terms=MS_TERMS)])
        report, journal = self.run_critic(model)
        reading = next(entry for entry in journal if entry["action"] == "critic_read")
        self.assertEqual(report["candidate_count"], 1)
        candidate = report["securities"][0]["candidates"][0]
        self.assertEqual((candidate["sha256"], candidate["publication_date"]), (document.sha256, "2026-10-14"))
        self.assertEqual(reading["outcome"], "candidate_added")
        self.assertEqual(reading["field_rejections"], {})
        grounded = {field["field"]: field for field in candidate["field_suggestions"]
                    if field["extractor"] == "model_critic_v1"}
        self.assertEqual(set(grounded), {"distribution_amount", "record_date", "pay_date"})
        self.assertTrue(all(valid_span(document.text, row["quote"], row["span"]) for row in grounded.values()))
        self.assertEqual(self.run_critic(model)[0], report)
        self.assertEqual(len(model.calls), 1)
        with connect(self.root / "events.sqlite") as db:
            setup(db)
            queued = enqueue_discovery(db, report)
            self.assertEqual(queued["queued"], 1)
            self.assertEqual(queued["dispositions"][0]["outcome"], "queued")
            self.assertEqual(enqueue_discovery(db, report)["dispositions"][0]["outcome"], "already_queued")
            self.assertEqual(db.execute("SELECT count(*) FROM discovery_signoff").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT count(*) FROM event_version").fetchone()[0], 0)

    def test_critic_assesses_the_exact_target_payment_date_from_the_original(self):
        document = self.load_exhibit()
        earlier_url = "https://www.sec.gov/Archives/edgar/data/895421/earlier-release.htm"
        earlier = self.fetcher._write_cache(
            earlier_url,
            b"<p>The board declared a quarterly cash dividend of US$1.10 per share of common stock, "
            b"payable on November 6, 2026 to shareholders of record on October 23, 2026.</p>",
            200, "text/html", official=True,
        )
        prior = {"url": earlier_url, "sha256": earlier["sha256"], "publication_date": "2026-10-07",
                 "source_type": "REGULATOR", "field_suggestions": []}
        for payment_day, matches in ((date(2026, 11, 13), True), (date(2026, 11, 12), False)):
            with self.subTest(payment_day=payment_day):
                model = FixtureClient([dict(kind="current", passage=1, quote=MS_DECLARATION, terms=MS_TERMS)])
                report, journal = self.run_critic(model, target_payment_date=payment_day, prior_candidates=[prior])
                self.assertEqual(report["candidate_count"], 2)
                reading = next(entry for entry in journal if entry["action"] == "critic_read")
                earlier_assessment, assessment = [entry for entry in journal if entry["action"] == "evidence_assessed"]
                self.assertEqual(earlier_assessment["assessment"]["events"][0]["fields"]["pay_date"], "2026-11-06")
                self.assertLess(reading["seq"], assessment["seq"])
                self.assertEqual(assessment["assessment"]["sha256"], document.sha256)
                self.assertEqual(assessment["assessment"]["events"][0]["fields"]["pay_date"], "2026-11-13")
                agent = report["securities"][0]["research_agent"]
                self.assertEqual(agent["continuation"]["state"], "waiting_sources")
                need = agent["remaining_evidence_need"]
                if matches:
                    self.assertEqual(need["fields"]["pay_date"], payment_day.isoformat())
                    self.assertEqual(need["missing"], ["currency"])
                    self.assertTrue(need["component_unresolved"])
                else:
                    self.assertIsNone(need)

    def test_critic_reports_the_rejected_fields_and_omits_the_candidate(self):
        self.load_exhibit()
        terms = {**MS_TERMS, "amount": ["2.15", MS_TERMS["amount"][1]],
                 "pay_date": ["2026-10-30", MS_TERMS["record_date"][1]]}
        model = FixtureClient([dict(kind="current", passage=1, quote=MS_DECLARATION, terms=terms)])
        report, journal = self.run_critic(model)
        reading = next(entry for entry in journal if entry["action"] == "critic_read")
        self.assertEqual(report["candidate_count"], 0)
        self.assertEqual(reading["outcome"], "rejected")
        self.assertEqual(reading["reason"], "amount_rejected")
        self.assertEqual(reading["accepted_fields"], ["record_date"])
        self.assertIn("value does not appear", reading["field_rejections"]["amount"][0])
        self.assertIn("does not support this date role", reading["field_rejections"]["pay_date"][0])

    def test_aggregate_amount_still_has_no_per_share_evidence(self):
        quote = "The board declared a $1.15 million quarterly dividend payable on November 13, 2026."
        terms, rejected = passage_terms(quote, 0, {"amount": ["1.15", "$1.15 million quarterly dividend"]})
        self.assertEqual(terms, {})
        self.assertEqual(rejected, ["amount"])
