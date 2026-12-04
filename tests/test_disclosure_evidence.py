from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from d2d.disclosure_evidence import currency_codes, verified_listing
from d2d.research_resolution import add_currency_evidence, bind_listing
from d2d.net import Fetcher, Recorder


class DisclosureEvidenceTests(unittest.TestCase):
    def test_currency_requires_explicit_denomination(self):
        self.assertEqual(currency_codes("$0.42 per share"), set())
        self.assertEqual(currency_codes("0.42 U.S. dollars per share"), {"USD"})
        self.assertEqual(currency_codes("US$0.42 (C$0.57)"), {"USD", "CAD"})

    def test_regulator_cover_binds_exact_class_and_ticker(self):
        body = b"""<html><body><table><tr><th>Title of each class</th><th>Trading symbol(s)</th>
        <th>Name of each exchange on which registered</th></tr>
        <tr><td>Class A Common Stock</td><td>EXM</td><td>The Nasdaq Stock Market LLC</td></tr>
        <tr><td>Class B Common Stock</td><td>EXMB</td><td>The Nasdaq Stock Market LLC</td></tr></table></body></html>"""
        with TemporaryDirectory() as td:
            snapshots = Path(td)/"snapshots"
            f = Fetcher(snapshots, Recorder("fixture"), mode="replay")
            url = "https://www.sec.gov/Archives/edgar/data/9999/000000999931000001/example.htm"
            meta = f._write_cache(url, body, 200, "text/html")
            seed = dict(url=url, sha256=meta["sha256"], filing_date="2031-02-06",
                        cik=9999, form="10-Q", accession="0000009999-31-000001")
            listing = verified_listing(snapshots,seed,"EXM",9999,"2031-03-01")
            self.assertEqual(listing["share_class"],"A")
            self.assertEqual(listing["cells"]["trading_symbol"]["quote"],"EXM")
            self.assertIsNone(verified_listing(snapshots,seed,"EXM",9998,"2031-03-01"))
            self.assertIsNone(verified_listing(snapshots,seed,"EXM",9999,"2032-03-01"))
            self.assertIsNone(verified_listing(snapshots,seed,"EXM",9999,"2031-02-01"))
            event = {"class_scope":{"quote":"Class A common stock and Class B common stock"},
                     "issues":["security_class_unresolved","multiple_common_classes_require_identity_binding","terms_incomplete"]}
            bind_listing([event],dict(listing,share_class="C"))
            self.assertIn("security_class_unresolved",event["issues"])
            bind_listing([event],listing)
            self.assertEqual(event["issues"],["terms_incomplete"])

    def test_corroboration_requires_same_event_and_preserves_quote_source(self):
        def doc(sha, *, code=None, pay="2031-03-25", component="regular"):
            values = dict(amount="0.27",record_date="2031-03-12",pay_date=pay)
            fields = {key:{"value":value,"quote":value,"span":[0,len(value)]} for key,value in values.items()}
            if code:
                fields["currency"]={"value":code,"quote":code,"span":[5,8]}
            return dict(sha256=sha,url=f"https://issuer.test/{sha}",publication_date="2031-03-01",issues=[],
                        rule_events=[dict(fields=fields,component=component,issues=[])])
        base=doc("base")
        a=doc("other",code="USD")
        wrong_date=doc("wrong",code="CAD",pay="2031-04-25")
        wrong_component=doc("special",code="GBP",component="special")
        add_currency_evidence([base,a,wrong_date,wrong_component])
        ev=base["rule_events"][0]
        self.assertEqual(ev["currency_corroboration"]["sources"][0]["sha256"],"other")
        self.assertNotIn("currency",ev["fields"])
        conflicting=doc("conflicting",code="CAD")
        add_currency_evidence([base,a,conflicting])
        self.assertIn("official_currency_conflict",base["issues"])
        self.assertNotIn("currency_corroboration",ev)
