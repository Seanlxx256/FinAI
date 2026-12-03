import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from d2d.net import Fetcher, Recorder
from d2d.sources.sec import ARCHIVE, SUBMISSIONS_URL, TICKER_MAP_URL
from d2d.us_discovery import discover, live_sec_fetcher
from d2d.model import SourceType, to_json
from test_ai_shadow import DOC_TEXT


class OfficialDiscoveryTest(unittest.TestCase):
    def test_candidate_and_missing_snapshot_are_reported_without_claims(self):
        with tempfile.TemporaryDirectory() as tmp:
            fetcher = Fetcher(Path(tmp) / 'snapshots', Recorder('discovery'), mode='replay')

            def put(url, content):
                json_body = isinstance(content, dict)
                data = json.dumps(content) if json_body else content
                fetcher._write_cache(url, data.encode(), 200, 'application/json' if json_body else 'text/html')

            put(TICKER_MAP_URL, {'0': {'ticker': 'AAPL', 'cik_str': 1}})
            acc = ['0000000001-26-000001', '0000000001-26-000002']
            put(SUBMISSIONS_URL.format(cik=1), {'filings': {'recent': {
                'filingDate': ['2026-11-02', '2026-11-03'], 'form': ['8-K', '8-K'],
                'accessionNumber': acc, 'primaryDocument': ['a.htm', 'b.htm']}}})
            base = ARCHIVE.format(cik=1, acc=acc[0].replace('-', ''))
            put(base + 'index.json', {'directory': {'item': [{'name': 'ex99-1.htm'}]}})
            put(base + 'ex99-1.htm', DOC_TEXT)
            home = 'https://ir.example.test/'
            put(home, '<a href="/news/2026-11-03-dividend">Dividend release</a>')
            put(home + 'news/2026-11-03-dividend', '<link rel="canonical" href="/news/2026-11-03-dividend">'
                '<meta property="article:published_time" content="2026-11-03">' + DOC_TEXT)
            report = discover(fetcher, ['AAPL'], date(2026, 11, 1), date(2026, 11, 30),
                              issuer_registry={'AAPL': {'ir_home': home}})
        issuer = report['securities'][0]
        self.assertEqual(issuer['sec']['matching_filings'], 2)
        self.assertGreater(issuer['attempt_counts']['NO_SNAPSHOT'], 0)
        self.assertEqual({c['source_type'] for c in issuer['candidates']}, {'REGULATOR', 'ISSUER'})
        self.assertTrue(all(c['status'] == 'needs_event_review' for c in issuer['candidates']))
        self.assertTrue(json.loads(to_json(report))['securities'][0]['attempts'])

    def test_live_sec_fetcher_refuses_non_sec_sources_before_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            fetcher = live_sec_fetcher(Path(tmp) / 'snapshots', Recorder('discovery'))
            result = fetcher.fetch('https://ir.example.test/page', source_type=SourceType.ISSUER, step='test')
        self.assertFalse(result.ok)
        self.assertIn('not allowed', result.error)
