import contextlib
from datetime import date, timedelta
import gzip
import hashlib
import json
import os
from pathlib import Path
import pwd
import sqlite3
import tempfile
import unittest

from d2d import decision_assurance as assurance
from d2d import us_batch
from d2d.batch_audit import digest
from d2d.model import Claim, SourceType
from d2d.net import Fetcher, Recorder
from d2d.publication import publish
from d2d.source_review import inspect
from d2d.sources.vendor import build_claim, SITE


class AssuranceControls(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.fetcher = Fetcher(self.root/"snapshots",Recorder("test"),mode="replay")

    def test_frozen_claim_scoring_never_publishes_and_preserves_unknown_denominators(self):
        journal, ref = self.root/"journal.sqlite",self.root/"reference.sqlite"
        ticker = "EXM"
        claim = Claim("case",ticker,"2026-12-01",fields={"distribution_amount":"0.42"})
        source = "https://issuer.test/disclosure"
        blob = b"<html><body>Issuer declares a cash dividend of USD 0.43 per share.</body></html>"
        captured = self.fetcher._write_cache(source,blob,200,"text/html")
        published = publish(journal,claim,{"status":"VERIFIED","route_version":"test","fields":[],
            "reason_codes":[],"security":{"cik":123},"documents":[],"evidence":[]},None,0)
        scope = assurance.freeze(journal,{ticker:{"ir_home":"https://issuer.test/news"}})
        self.assertNotIn("VERIFIED",json.dumps(scope))
        self.assertIsNone(assurance.score(journal,ref,scope)["release_without_reference_support"]["rate"])
        operator = pwd.getpwuid(os.geteuid()).pw_name
        roster = self.root/"reviewers.json"
        roster.write_text(json.dumps([operator]));roster.chmod(0o600)
        q="USD 0.43 per share"
        text="Issuer declares a cash dividend of USD 0.43 per share."
        checked = {"field":"distribution_amount","claimed":"0.42","result":"conflict","url":source,
                   "sha256":captured["sha256"],"published_at":"2026-11-30","span":[text.index(q),text.index(q)+len(q)],"quote":q}
        answer={"reviewer":operator,"scope_sha256":digest(scope),"claim_key":published["coordination"]["claim_key"],
                "revision":1,"expected_reference_version":0,"expected_status":"BLOCKED",
                "reason":"Different per-share amount in the issuer disclosure","comparisons":[checked]}
        with self.assertRaises(ValueError):
            assurance.sign(ref,scope,dict(answer,reviewer="not-enrolled"),[self.fetcher.cache_dir])
        for patch in ({"sha256":"a"*64},{"span":[0,9]},{"url":"https://other.test/disclosure"},
                      {"published_at":"2026-12-02"},{"claimed":"0.43"}):
            with self.assertRaises(ValueError):
                assurance.sign(ref,scope,dict(answer,comparisons=[dict(checked,**patch)]),[self.fetcher.cache_dir])
        with self.assertRaisesRegex(ValueError,"critical term"):
            assurance.sign(ref,scope,dict(answer,expected_status="VERIFIED"),[self.fetcher.cache_dir])
        assurance.sign(ref,scope,answer,[self.fetcher.cache_dir])
        self.assertTrue(assurance.sign(ref,scope,answer,[self.fetcher.cache_dir])["already_signed"])
        measured = assurance.score(journal,ref,scope)
        self.assertEqual(measured["release_without_reference_support"],{"numerator":1,"denominator":1,"rate":1})
        with contextlib.closing(sqlite3.connect(journal)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM claim_publication").fetchone()[0],1)

    def test_frozen_future_window_refuses_early_execution_and_registry_drift(self):
        start = date.today()+timedelta(days=14)
        end = start+timedelta(days=6)
        scope = {"market":"US","closed_windows_only":True,"issuers":{"EXM":123},
                 "issuer_archives":{"EXM":"https://issuer.test/news"},
                 "windows":[{"id":"future","start":str(start),"end":str(end)}]}
        cohort=self.root/"cohort.json";cohort.write_text(json.dumps(scope))
        db=self.root/"batch.sqlite"
        us_batch.initialize(db,["EXM"],str(start),str(end),[self.fetcher.cache_dir],cohort=cohort)
        with self.assertRaisesRegex(ValueError,"window has not closed"):
            us_batch.run(db)
        registry=self.root/"registry.json";registry.write_text(json.dumps({"EXM":{"ir_home":"https://other.test"}}))
        with self.assertRaisesRegex(ValueError,"pre-registration"):
            us_batch.initialize(self.root/"other.sqlite",["EXM"],str(start),str(end),
                                [self.fetcher.cache_dir],issuer_registry=registry,cohort=cohort)

    def test_vendor_gzip_provenance_and_ambiguous_values(self):
        url=SITE.format(ticker="exm")
        headers="<tr><th>Ex-Dividend Date</th><th>Cash Amount</th></tr>"
        def row(day,amt):
            return f"<tr><td>{day}</td><td>{amt}</td></tr>"
        def claim(rows):
            raw=gzip.compress(("<table>"+headers+rows+"</table>").encode())
            meta=self.fetcher._write_cache(url,raw,200,"text/html")
            return meta,build_claim(self.fetcher,"EXM","2026-12-01")
        old=row("2026-09-10","USD 0.20")
        meta,(valid,info)=claim(old+row("2026-11-05","USD 0.42"))
        self.assertEqual(str(valid.fields["distribution_amount"]),"0.42")
        self.assertEqual(valid.provenance["verbatim_row"]["cash amount"],"USD 0.42")
        self.assertEqual(valid.provenance["retrieved_at"],meta["fetched_at"])
        for rows in (old+row("2026-11-05","USD 0.42 to 0.46"),old+row("2026-11-05","$0.42")+row("2026-11-05","$0.60")):
            _,(invalid,info)=claim(rows)
            self.assertIsNone(invalid);self.assertIn("review",info["error"])

    def test_secondary_reader_cannot_render_a_block_page(self):
        url="https://issuer.test/news"
        meta=self.fetcher._write_cache(url,b"<title>Just a moment</title>Checking your browser",200,"text/html")
        result=inspect(self.fetcher.cache_dir,url,meta["sha256"],"render")
        self.assertEqual(result["status"],"ineligible_source")
        self.assertTrue(result["review_required"])

    def test_written_and_numeric_amounts_require_agreement(self):
        from d2d.extract import extract_dividend_fields, written_amount_conflicts
        from d2d.coordinator import coordinate
        doc = ("The board declared a quarterly dividend of one dollar and seventy-eight cents ($1.78) per share, "
               "payable December 10, 2026, to all holders of common stock as shown on the transfer records "
               "of the corporation at the close of business on November 18, 2026.")
        fields={e.field_name:str(e.value) for e in extract_dividend_fields(doc)}
        self.assertEqual((fields["distribution_amount"],fields["record_date"]),("1.78","2026-11-18"))
        self.assertFalse(written_amount_conflicts(doc))
        mismatch=doc.replace("($1.78)","($1.87)")
        conflicts=written_amount_conflicts(mismatch)
        self.assertEqual(conflicts[0]["written"],"1.78")
        self.assertNotIn("distribution_amount",{e.field_name for e in extract_dividend_fields(mismatch)})
        result=coordinate(self.root/"journal.sqlite",Claim("case","EXM","2026-12-01"),
                          {"status":"BLOCKED","documents":[],"fields":[],"evidence":[],"reason_codes":[],
                           "route_version":"fixture","diagnostics":{"written_amount_conflicts":conflicts}})
        self.assertEqual(result["status"],"REVIEW_REQUIRED")

    def test_mining_uses_pinned_offsets_and_only_calibration(self):
        from d2d.experience import proposals
        docs=[]
        for i,label in enumerate(["calibration","calibration","retrospective_check"]):
            phrase=f"dividend of $0.{21+i} per share"
            url=f"https://issuer.test/release-{i}"
            raw=("<p>"+phrase+"</p>").encode()
            sha=self.fetcher._write_cache(url,raw,200,"text/html")["sha256"]
            v=f"0.{21+i}"
            item={"source":{"paragraph_id":"p1"},"fields":{"amount":v},"field_evidence":{
                "amount":{"value":v,"span":[0,len(phrase)],"quote":phrase}}}
            docs.append({"ticker":"EXM","split":label,"input":{"url":url,"sha256":sha},
                         "model":{"status":"scored","candidates":[item]},"rule_candidates":[item]})
        result=proposals({"documents":docs},[self.fetcher.cache_dir])
        self.assertEqual(result["other_splits_excluded"],1)
        self.assertEqual(result["proposals"][0]["duplicate_field_reads"],2)
        docs[0]["model"]["candidates"][0]["field_evidence"]["amount"]["span"]=[1,5]
        rejected=proposals({"documents":docs},[self.fetcher.cache_dir])
        self.assertEqual(rejected["rejected_field_reads"],1)
        self.assertEqual(rejected["proposals"],[])

    def test_readonly_historical_cache_preserves_origin_scope(self):
        url="https://issuer.test/news"
        self.fetcher._write_cache(url,b"Original bytes",200,"text/plain")
        dest=Fetcher(self.root/"operational",Recorder("read"),mode="replay",allowed_hosts={"issuer.test","stockanalysis.com"})
        dest.hosts_by_source={SourceType.ISSUER:{"issuer.test"},SourceType.VENDOR:{"stockanalysis.com"}}
        dest.read_only_fallbacks=(self.fetcher.cache_dir,)
        self.assertFalse(dest.fetch(url,source_type=SourceType.VENDOR,step="wrong_role").ok)
        doc=dest.fetch(url,source_type=SourceType.ISSUER,step="issuer")
        self.assertTrue(doc.ok)
        self.assertTrue(Path(doc.snapshot_path).is_relative_to(self.fetcher.cache_dir))
        self.assertFalse(any(dest.cache_dir.rglob("*.body")))
