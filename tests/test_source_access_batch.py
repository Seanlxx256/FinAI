from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from d2d.model import Outcome, SourceType
from d2d.net import Fetcher, Recorder, SourceAccessBatch


class SourceAccessBatchTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.batch = SourceAccessBatch()

    def fetcher(self, name, opener):
        return Fetcher(self.root / name / "snapshots", Recorder(name), opener=opener,
                       access_batch=self.batch)

    def fetch(self, fetcher, url):
        fetcher.fetch(url, source_type=SourceType.REGULATOR, step="get")
        return fetcher.recorder.attempts[-1]

    def test_policy_refusal_is_shared_across_securities_without_a_second_request(self):
        error = HTTPError("https://www.sec.gov/robots.txt", 403, "denied", {}, None)
        one, two = Mock(side_effect=error), Mock()
        a, b = self.fetcher("A", one), self.fetcher("B", two)
        for fetcher, suffix in ((a, "one"), (b, "two")):
            attempt = self.fetch(fetcher, f"https://www.sec.gov/Archives/{suffix}")
            self.assertEqual(attempt.outcome, Outcome.ROBOTS_DISALLOWED)
            self.assertIsNone(attempt.http_status)
        one.assert_called_once()
        two.assert_not_called()
        self.assertEqual(self.batch.report()["shared_skips"], 1)
        self.assertEqual(self.batch.report()["failures"][0]["scope"], "host")

    def test_rate_limit_expires_and_document_refusal_stays_specific_to_its_url(self):
        limited, forbidden = "https://issuer.test/one", "https://issuer.test/two"
        one = Mock(side_effect=HTTPError(limited, 429, "limit", {"Retry-After": "90"}, None))
        two = Mock(side_effect=[HTTPError(forbidden, 403, "denied", {}, None),
                                HTTPError(limited, 404, "missing", {}, None)])
        a, b = self.fetcher("A", one), self.fetcher("B", two)
        for f in (a, b):
            f.robots._apply("issuer.test", "User-agent: *\nDisallow:", "parsed")
        with patch("d2d.net.time.monotonic", side_effect=lambda: current):
            current = 100
            self.assertEqual(self.fetch(a, limited).http_status, 429)
            current = 189
            self.assertEqual(self.fetch(b, forbidden).http_status, 429)
            two.assert_not_called()
            current = 191
            self.assertEqual(self.fetch(b, forbidden).http_status, 403)
            self.assertEqual(self.fetch(a, forbidden).outcome, Outcome.ACCESS_DENIED)
            current = 193
            self.assertEqual(self.fetch(b, limited).outcome, Outcome.NOT_FOUND)
        self.assertEqual(two.call_count, 2)
        self.assertEqual(self.batch.report()["shared_skips"], 2)

    def test_path_specific_disallow_does_not_suspend_origin(self):
        opener = Mock(side_effect=HTTPError("https://issuer.test/news", 404, "missing", {}, None))
        a, b = self.fetcher("A", opener), self.fetcher("B", opener)
        for f in (a, b):
            f.robots._apply("issuer.test", "User-agent: *\nDisallow: /private", "parsed")
        self.assertEqual(self.fetch(a, "https://issuer.test/private").outcome, Outcome.ROBOTS_DISALLOWED)
        self.assertEqual(self.fetch(b, "https://issuer.test/news").outcome, Outcome.NOT_FOUND)
        opener.assert_called_once()
        self.assertEqual(self.batch.report()["failures"], [])
