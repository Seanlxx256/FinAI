from datetime import date
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from d2d.net import Fetcher, Recorder
from d2d.release_recovery import inspect_release


class AttributedReleaseRecoveryTests(unittest.TestCase):
    def test_attributed_release_is_research_only_and_requires_matching_issuer(self):
        url = "https://www.nasdaq.com/press-release/example-results"
        identity_url = "https://data.sec.gov/submissions/CIK0000001234.json"
        html = """<html><article><p>Published</p><p>Oct 30, 2031 6:15am EDT</p>
        <p>Example Tools Corporation (NYSE: EXM) reported its quarterly results.</p>
        <p>The board declared a regular quarterly dividend of one dollar and seventy-eight cents
        ( $1.78 ) per share, payable December 10, 2031 to shareholders of record on November 18, 2031.</p>
        <p>View source version on businesswire.com: https://www.businesswire.com/news/home/20311030123456/en/</p>
        <p>Source: Example Tools Corporation</p><p>The views and opinions expressed herein</p></article></html>"""
        with TemporaryDirectory() as td:
            cache=Path(td)/"snapshots"
            fetcher=Fetcher(cache,Recorder("fixture"),mode="replay")
            identity=json.dumps({"name":"EXAMPLE TOOLS CORP","cik":"1234","tickers":["EXM"]})
            identity_meta=fetcher._write_cache(identity_url,identity.encode(),200,"application/json")
            def inspect(body, **changes):
                options=dict(ticker="EXM",cik=1234,submissions_cache=cache,
                             submissions_sha=identity_meta["sha256"],start=date(2031,10,1),end=date(2031,10,31))
                meta=fetcher._write_cache(url,body.encode(),200,"text/html")
                return inspect_release(cache,url,meta["sha256"],**(options|changes))
            result=inspect(html)
            self.assertEqual(result["source_role"],"VENDOR")
            self.assertIsNone(result["verdict"])
            self.assertEqual(result["state"],"needs_independent_official_evidence")
            fields=result["events"][0]["field_evidence"]
            self.assertEqual((fields["amount"]["value"],fields["pay_date"]["value"]),("1.78","2031-12-10"))
            self.assertNotIn("currency",fields)
            with self.assertRaisesRegex(ValueError,"issuer attribution"):
                inspect(html.replace("Source: Example Tools Corporation","Source: Other Tools Corporation"))
            with self.assertRaisesRegex(ValueError,"requested window"):
                inspect(html,start=date(2031,10,31))
            with self.assertRaisesRegex(ValueError,"unique source wire link"):
                inspect(html.replace("https://www.businesswire.com","https://example.org"))
            with self.assertRaisesRegex(ValueError,"does not match this security"):
                inspect(html,ticker="EXMB")
