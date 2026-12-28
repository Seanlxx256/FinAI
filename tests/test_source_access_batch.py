import json
from pathlib import Path
import ssl
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, Mock, call, patch
from urllib.error import HTTPError, URLError

from d2d.model import Outcome, SourceType
from d2d.net import Fetcher, Recorder, SourceAccessBatch
from d2d.robots import UNREACHABLE_RETRY_SECONDS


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

    def policy_response(self):
        response = MagicMock()
        response.__enter__.return_value = response
        response.headers = {"Content-Type": "text/plain"}
        response.read.return_value = b"User-agent: *\nDisallow: /private"
        return response

    def test_robots_reconnects_after_tls_eof_before_fetching_document(self):
        missing = HTTPError("https://www.sec.gov/Archives/doc", 404, "fixture", {}, None)
        opener = Mock(side_effect=[URLError(ssl.SSLEOFError(8, "lost connection")),
                                   self.policy_response(), missing])
        fetcher = self.fetcher("A", opener)
        with patch("d2d.robots.time.sleep") as sleep:
            self.assertEqual(self.fetch(fetcher, "https://www.sec.gov/Archives/doc").outcome,
                             Outcome.NOT_FOUND)
        sleep.assert_called_once_with(1.0)
        self.assertEqual([args[0].full_url for args, _ in opener.call_args_list],
                         ["https://www.sec.gov/robots.txt"] * 2 + ["https://www.sec.gov/Archives/doc"])
        meta = json.loads((fetcher.robots.cache_dir / "www.sec.gov.json").read_text())
        self.assertEqual(meta["attempts"], [{"state": "unreachable", "detail": "tls_SSLEOFError"},
                                           {"state": "parsed", "detail": ""}])
        self.assertEqual(self.batch.report()["failures"], [])

    def test_robots_reprobes_after_cooldown_in_same_fetcher(self):
        opener = Mock(side_effect=[TimeoutError("fixture") for _ in range(3)] + [self.policy_response()])
        fetcher = self.fetcher("A", opener)
        url = "https://www.sec.gov/private"
        with patch("d2d.robots.time.time", side_effect=lambda: current), \
                patch("d2d.net.time.monotonic", side_effect=lambda: current), \
                patch("d2d.robots.time.sleep") as sleep:
            current = 1_000
            self.assertEqual(self.fetch(fetcher, url).outcome, Outcome.ROBOTS_DISALLOWED)
            self.assertEqual(opener.call_count, 3)
            current += UNREACHABLE_RETRY_SECONDS - 1
            self.fetch(fetcher, url)
            self.assertEqual(opener.call_count, 3)
            current += 2
            attempt = self.fetch(fetcher, url)
            self.assertEqual(attempt.detail, "path disallowed by robots.txt")
            self.assertEqual(opener.call_count, 4)
        self.assertEqual(sleep.call_args_list, [call(1.0), call(2.0)])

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

    def test_index_timeout_is_not_retried_and_cooldown_skip_is_not_a_request(self):
        opener = Mock(side_effect=TimeoutError("no headers"))
        fetcher = Fetcher(self.root / "index" / "snapshots", Recorder("index"),
                          opener=opener, access_batch=self.batch, network_retries=0)
        fetcher.robots._apply("index.test", "User-agent: *\nDisallow:", "parsed")
        first = self.fetch(fetcher, "https://index.test/first")
        skipped = self.fetch(fetcher, "https://index.test/second")
        self.assertEqual(first.outcome, Outcome.TIMEOUT)
        self.assertIn("waiting for headers", first.detail)
        self.assertEqual(skipped.outcome, Outcome.SKIPPED_COOLDOWN)
        self.assertEqual(self.batch.report()["shared_skips"], 1)
        opener.assert_called_once()

    def test_path_specific_disallow_does_not_suspend_origin(self):
        opener = Mock(side_effect=HTTPError("https://issuer.test/news", 404, "missing", {}, None))
        a, b = self.fetcher("A", opener), self.fetcher("B", opener)
        for f in (a, b):
            f.robots._apply("issuer.test", "User-agent: *\nDisallow: /private", "parsed")
        self.assertEqual(self.fetch(a, "https://issuer.test/private").outcome, Outcome.ROBOTS_DISALLOWED)
        self.assertEqual(self.fetch(b, "https://issuer.test/news").outcome, Outcome.NOT_FOUND)
        opener.assert_called_once()
        self.assertEqual(self.batch.report()["failures"], [])
