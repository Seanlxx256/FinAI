"""Regression cases from the first US dividend acceptance pass."""
from contextlib import closing
from datetime import date, timedelta
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from d2d.forward_coverage import sign, score
from d2d.review_policy import transition
from d2d.publication import affected_component
from d2d.us_monitor import tick


class AcceptanceRepairs(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.window = {"id":"test","start":"2026-11-04","end":"2026-11-17"}
        self.cohort = {"issuers":{"AA":1},"windows":[self.window]}
        self.index = "https://data.sec.gov/submissions/CIK0000000001.json"
        self.body = {"cik":1,"filings":{"recent":{"form":[],"filingDate":[]},"files":[]}}
        self.answer = {"window":"test","ticker":"AA","reviewer":"test","expected_version":0,
                       "scope":"SEC submissions","events":[],"gaps":[]}

    def snapshot(self,url,body,when):
        key = hashlib.sha256(url.encode()).hexdigest()
        base = self.root/key[:2]/key
        base.parent.mkdir(exist_ok=True)
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        digest = hashlib.sha256(raw).hexdigest()
        base.with_suffix(".body").write_bytes(raw)
        metadata = {"url":url,"sha256":digest,"fetched_at":when,"http_status":200,
                    "content_type":"text/html" if isinstance(body, bytes) else "application/json"}
        base.with_suffix(".json").write_text(json.dumps(metadata))
        return {"url":url,"sha256":digest}

    def sign(self):
        with patch("d2d.forward_coverage.authorized_reviewer"):
            return sign(self.root/"reference.sqlite",self.cohort,"hash",self.answer,self.root)

    def test_directory_must_cover_last_new_york_day_and_referenced_pages(self):
        self.answer["inventory"] = [self.snapshot(self.index,self.body,"2026-11-18T01:00:00Z")]
        with self.assertRaisesRegex(ValueError,"after the complete"):
            self.sign()
        name = "CIK0000000001-submissions-001.json"
        self.body["filings"]["files"] = [{"name":name,"filingFrom":"2026-01-01","filingTo":"2026-11-05"}]
        self.answer["inventory"] = [self.snapshot(self.index,self.body,"2026-11-18T05:00:00Z")]
        with self.assertRaisesRegex(ValueError,"historical filing indexes"):
            self.sign()
        self.answer["inventory"].append(self.snapshot("https://data.sec.gov/submissions/"+name,
                                                     {"filingDate":["2026-11-05"],"form":["8-K"]},"2026-11-18T05:00:00Z"))
        self.assertEqual(self.sign()["version"],1)

    def test_signed_answer_cannot_turn_pending_discovery_into_scored(self):
        self.answer["inventory"] = [self.snapshot(self.index,self.body,"2026-11-18T05:00:00Z")]
        self.sign()
        data = {"audit":{"status":"verified"},"config":self.window,"coverage":[{"ticker":"AA","status":"pending"}],
                "documents":[]}
        def check(status, count):
            with patch("d2d.us_batch.report",return_value=data):
                result = score(self.root/"reference.sqlite",self.cohort,"hash",["batch"])
            self.assertEqual(result["windows"][0]["status"],status)
            self.assertEqual(result["scored"],count)
        check("not_started",0)
        data["coverage"] = [{"ticker":"AA","origin":"cache_discovery","coverage_gaps":[], "recovery_decisions":[
            dict(self.answer["inventory"][0],action="selected")]}]
        data["documents"] = [{"status":"pending","digest":"one","links":[{"ticker":"AA"}]}]
        check("partial",0)
        data["documents"][0]["status"] = "snapshot_unavailable"
        check("source_gap",0)
        data["documents"][0]["status"] = "done"
        check("scored",1)
        with closing(sqlite3.connect(self.root/"reference.sqlite")) as db, db:
            db.execute("UPDATE window_answer SET answer=json_remove(answer,'$.inventory_policy')")
        check("requires_resign",0)

    def test_end_to_end_recall_counts_signed_misses_and_excludes_supplied_documents(self):
        db = self.root / "reference.sqlite"
        self.answer["inventory"] = [self.snapshot(self.index, self.body, "2026-11-18T05:00:00Z")]
        self.sign()
        # Scoring fixture: the two independently labelled events have distinct source bytes.
        events = [{"event":{"source_event_id":key},"document":{"sha256":key}} for key in ("one","two")]
        with closing(sqlite3.connect(db)) as connection, connection:
            connection.execute("UPDATE window_answer SET answer=json_set(answer,'$.events',json(?))",
                               (json.dumps(events),))
        row = {"ticker":"AA","origin":"cache_discovery","coverage_gaps":["source_attempt_deferred"],
               "recovery_decisions":[{"url":"https://issuer.test/release","sha256":"one","action":"selected"}]}
        batch = {"audit":{"status":"verified"},"config":self.window,"coverage":[row],
                 "documents":[{"digest":"one","status":"done","links":[{"ticker":"AA"}]}]}
        def observe():
            with patch("d2d.us_batch.report", return_value=batch):
                return score(db, self.cohort, "hash", ["batch"])
        result = observe()
        self.assertEqual(result["scored"], 0)
        self.assertEqual(result["end_to_end"]["event_disclosure_recall"], 0.5)
        self.assertEqual(result["windows"][0]["end_to_end"]["not_found_event_ids"], ["two"])
        row["origin"] = "manifest"
        self.assertEqual(observe()["end_to_end"]["events_with_source_found"], 0)
        self.assertEqual(score(db,self.cohort,"hash",[])["end_to_end"]["execution_status"], {"missing_run":1})
        self.assertIsNone(score(db,self.cohort,"another-cohort",[])["end_to_end"]["event_disclosure_recall"])

    def test_zero_ranked_links_requires_independent_archive_and_matching_pins(self):
        home, older = "https://issuer.test/news", "https://issuer.test/news?page=2"
        registry = {"AA": {"ir_home": home}}
        db = self.root / "reference.sqlite"
        timestamp = "2026-11-18T12:00:00Z"
        def archive(url, date_text, link=""):
            body = ("<html><article>" + date_text + " Official investor releases for this issuer. " * 10
                    + link + "</article></html>").encode()
            return self.snapshot(url, body, timestamp)
        index = self.snapshot(self.index, self.body, timestamp)
        page_two = archive(older, "October 30, 2026")
        self.answer["inventory"] = [index, archive(home, "November 14, 2026"), page_two]
        config = dict(self.window, registry=registry)
        row = {"ticker":"AA", "origin":"cache_discovery", "sec":{"status":"examined"}, "ir":{"status":"examined",
               "candidate_links":0,"links_attempted":0}, "recovery_decisions":[]}
        data = {"audit":{"status":"verified"}, "config":config, "coverage":[row], "documents":[]}
        def observe():
            with patch("d2d.us_batch.report", return_value=data):
                return score(db,self.cohort,"hash",["batch"])["windows"][0]
        self.assertEqual((observe()["execution_status"], observe()["source_status"], observe()["reference_status"]),
                         ("finished","unproven","unsigned"))
        with patch("d2d.forward_coverage.authorized_reviewer"):
            with self.assertRaisesRegex(ValueError, "registered issuer archive"):
                sign(db,self.cohort,"hash",self.answer,self.root,registry)
            self.answer["issuer_archive_review"] = {"start":self.window["start"],"end":self.window["end"],
                "pagination_checked":True,"pages":[home, older],"releases":[],
                "boundary_evidence":{"url":older,"quote":"October 30, 2026"}}
            with self.assertRaisesRegex(ValueError,"pagination links"):
                sign(db,self.cohort,"hash",self.answer,self.root,registry)
            page_one = archive(home, "November 14, 2026", '<a href="?page=2">Older releases</a>')
            self.answer["inventory"] = [index,page_one,page_two]
            sign(db,self.cohort,"hash",self.answer,self.root,registry)
        row["recovery_decisions"] = [dict(v,action="selected") for v in (index,page_one)]
        self.assertEqual(observe()["status"], "source_gap")
        self.assertEqual(observe()["source_observation"]["missing_reviewed_urls"], [older])
        row["recovery_decisions"].append(dict(page_two,action="selected",sha256="f"*64))
        self.assertEqual(observe()["source_observation"]["different_snapshot_urls"], [older])
        row["recovery_decisions"][-1].update(page_two)
        self.assertEqual((observe()["reference_status"],observe()["source_status"],observe()["status"]),
                         ("signed","reviewed_inventory_matched","scored"))

    def test_policy_validation_requires_independent_bytes_and_source_metadata(self):
        db = self.root/"policy.sqlite"
        proposal = {"id":"p","expected_version":0,"market":"US","event_type":"CASH_DISTRIBUTION",
                    "host":"issuer.test","phrase":"special distribution","rationale":"fixture",
                    "example_sha256":"a"*64,"expires":str(date.today()+timedelta(days=90))}
        transition(db,"propose",proposal)
        examples = []
        for i,phrase in enumerate(("special distribution","annual sales")):
            path = self.root/f"doc{i}.body"
            raw = ("<html><article>"+("The company announced "+phrase+" to its shareholders. ")*25+"</article></html>").encode()
            path.write_bytes(raw)
            meta = {"url":f"https://issuer.test/{i}","sha256":hashlib.sha256(raw).hexdigest(),"content_type":"text/html"}
            path.with_suffix(".json").write_text(json.dumps(meta))
            examples.append(dict(meta,document=str(path),expect_review=i==0))
        submission = {"id":"p","expected_version":1,"reviewer":"test","reason":"fixture"}
        with patch("d2d.review_policy.authorized_reviewer"):
            with self.assertRaisesRegex(ValueError,"distinct"):
                transition(db,"activate",dict(submission,validation=[examples[0],dict(examples[0],expect_review=False)]))
            with self.assertRaisesRegex(ValueError,"metadata"):
                transition(db,"activate",dict(submission,validation=[examples[0],dict(examples[1],url="https://other.test/")]))
            self.assertEqual(transition(db,"activate",dict(submission,validation=examples))["state"],"active")

    def test_removed_ticker_pauses_then_resumes_backlog(self):
        seen = []
        def discover(fetcher,tickers,start,end,**kwargs):
            seen.extend(tickers)
            return {"start":str(start),"end":str(end),"mode":"live","candidate_count":0,
                    "securities":[{"ticker":tickers[0],"sec":{"status":"examined"},"ir":{},
                                   "candidates":[],"attempts":[],"documents_available":0}]}
        day = date(2026,11,4)
        with patch("d2d.us_monitor.discover",side_effect=discover):
            for universe in (["AA","BB"],["AA"],["AA","BB"]):
                result = tick(self.root,universe,day,through=day,max_jobs=1)
                if universe==["AA"]:
                    self.assertEqual(seen,["AA"])
                    self.assertEqual(result["paused_tickers"],["BB"])
        self.assertEqual(seen,["AA","BB"])
        with closing(sqlite3.connect(self.root/"monitor.sqlite")) as db:
            self.assertEqual(db.execute("SELECT active FROM watch_change WHERE ticker='BB' ORDER BY seq").fetchall(),[(1,),(0,),(1,)])

    def test_ticker_and_normalized_input_require_the_same_review(self):
        def run(journal,*args):
            output = subprocess.check_output([sys.executable,"cli.py","run","--no-learn","--mode","replay",
                                              "--decisions-db",str(journal),*args],text=True)
            return json.JSONDecoder().raw_decode(output)[0]
        from d2d.publication import read_current
        first = self.root/"ticker.sqlite"
        ticker = run(first,"--ticker","AAPL","--as-of","2026-11-28")
        published = read_current(first,ticker["claim_key"])
        self.assertTrue(published["claim"]["strict_temporal"])
        record = dict(published["claim"],as_of_date=published["claim"]["as_of"])
        record["claim_provenance"] = {"source_record":{"source":"test","id":"one","revision":1}}
        source = self.root/"claim.json"
        source.write_text(json.dumps(record))
        other = run(self.root/"inbox.sqlite","--claim-file",str(source))
        self.assertEqual(ticker["status"],"REVIEW_REQUIRED")
        self.assertEqual(ticker["status"],other["status"])
        self.assertEqual(ticker["reasons"],other["reasons"])

    def test_official_component_change_then_full_document_withdrawal(self):
        from d2d.publication import publish, claim_key, read_current
        from d2d.decision_ops import operate
        from d2d.model import Claim
        db = self.root/"decisions.sqlite"
        digest = "d"*64
        special = Claim("s","TEST","2026-11-28",fields={"distribution_amount":"0.50"})
        rule = {"status":"VERIFIED","route_version":"fixture","fields":[],"reason_codes":[],"evidence":[
            {"doc_id":"one","quote":"special dividend 0.50 per share"}],"documents":[{"doc_id":"one","sha256":digest}]}
        scope = {"components":["regular"],"siblings":[{"component":"special","amount":"0.50"}]}
        publish(db,special,rule,None,0)
        scoped = operate(db,"source-change",digest=digest,change="regular amount corrected",event_scope=scope)
        self.assertEqual(scoped["affected_claims"],[])
        self.assertEqual(publish(db,special,rule,None,1)["coordination"]["revision"],1)
        # A late worker signing the revised component still encounters the stored change.
        regular = Claim("r","TEST","2026-11-28",fields={"distribution_amount":"0.27"})
        changed = dict(rule,evidence=[{"doc_id":"one","quote":"regular dividend 0.27 per share"}])
        self.assertEqual(publish(db,regular,changed,None,0)["status"],"REVIEW_REQUIRED")
        withdrawn = operate(db,"source-change",digest=digest,change="entire release withdrawn")
        self.assertEqual(len(withdrawn["affected_claims"]),2)
        self.assertEqual(read_current(db,claim_key(special))["status"],"REVIEW_REQUIRED")

    def test_component_ambiguity_cannot_exempt_an_event(self):
        scope = {"components":["regular"],"siblings":[{"component":"special","amount":"0.50"}]}
        payload = {"documents":[{"doc_id":"d","sha256":"hash"}],"claim":{"fields":{"distribution_amount":"0.50"}}}
        for quote, expected in [("special dividend 0.50 per share",False),("dividend 0.50 per share",True),
                                ("previously paid a special dividend 0.50 per share",True),
                                ("regular dividend and special dividend 0.50 per share",True)]:
            payload["evidence"] = [{"doc_id":"d","quote":quote}]
            self.assertEqual(affected_component(payload,"hash",scope),expected)
