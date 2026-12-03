"""Regressions for official acquisition, rule/agent coordination and revision handoff."""
import contextlib
from datetime import date
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from d2d import delivery, snapshots, us_refill
from d2d.decision_ops import operate
from d2d.model import Claim, SourceType
from d2d.net import Fetcher, Recorder
from d2d.publication import claim_key, publish, route_hint
from d2d.us_discovery import _links


class OperationalPaths(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_window_card_date_beats_old_headline_and_nav_never_becomes_evidence(self):
        reader = Fetcher(self.root, Recorder("test"), mode="replay")
        url = "https://issuer.test/news"
        article = "https://issuer.test/release/dividend"
        page = url + "?page=2"
        reader._write_cache(url,b'<li><a href="/release/dividend">Dividend announced</a><time datetime="2026-11-05"></time></li><a rel="next" href="?page=2">Next</a>',200,"text/html")
        reader._write_cache(page,b'<li><a href="/a-dividend">Dividend announced</a><time datetime="2024-01-01"></time></li><a rel="next" href="https://other.test/page">Next</a><a href="?page=2">2</a>',200,"text/html")
        reader._write_cache(article,b"<html>Dividend declared by the issuer.</html>",200,"text/html")
        docs,result = _links(reader,{"ir_home":url},date(2026,11,4),date(2026,11,17),1)
        self.assertEqual([d.url for d in docs],[article])
        self.assertEqual([p["url"] for p in result["archive_pages"]],[url,page])
        self.assertEqual(result["archive_stop"],"no_next_link")
        self.assertEqual(result["links_attempted"],1)
        docs,result = _links(reader,{"ir_home":url},date(2026,11,18),date(2026,12,1),1,max_pages=1)
        self.assertFalse(docs)
        self.assertEqual(result["next_page"],page)
        self.assertTrue(result["budget_limited"])

    def test_preserve_refresh_and_refuse_modified_bytes(self):
        reader = Fetcher(self.root, Recorder("test"),mode="replay")
        url = "https://issuer.test/news"
        old = reader._write_cache(url,b"original",200,"text/html")
        new = reader._write_cache(url,b"correction",200,"text/html", official=True)
        raw, meta, old_path = snapshots.pinned_pair(self.root,url,old["sha256"])
        self.assertEqual((raw,meta["url"],old_path.read_bytes()),(b"original",url,raw))
        fresh = reader.fetch(url,source_type=SourceType.ISSUER,step="test")
        self.assertEqual(Path(fresh.snapshot_path).read_bytes(),b"correction")
        reader._paths(url)[0].write_bytes(b"damaged")
        self.assertIsNone(reader._read_cache(url))
        with self.assertRaisesRegex(ValueError,"bytes differ"):
            snapshots.pinned_pair(self.root,url,new["sha256"])

    def test_refill_denial_restart_and_host_scope(self):
        url = "https://issuer.test/news"
        report = {"audit":{"status":"verified","head":"123"},"config":{"registry":{"AA":{"ir_home":url}},
                  "start":"2026-11-01","end":"2026-11-02"},"coverage":[{
                  "ticker":"AA","origin":"cache_discovery","recovery_decisions":[
                  {"url":u,"step":"official_ir_announcement","action":"defer"}
                  for u in [url,url+"/two","https://other.test/news","https://issuer.test:42/foo"]]}]}
        with patch.object(us_refill.us_batch,"report",return_value=report):
            work = us_refill.plan(["A","B"])
            self.assertEqual(len(work["targets"]),2)
            with patch("d2d.net.RobotsPolicy.check",return_value=(False,"robots.txt returned 401/403")):
                first = us_refill.capture(self.root,work,max_targets=3,per_host=2,seconds=2)
            self.assertEqual(first["outcomes"],{"declared_access_denial":1})
            with patch.object(Fetcher,"fetch",side_effect=AssertionError("unexpected retry")):
                again = us_refill.capture(self.root,work,max_targets=3,per_host=2,seconds=2)
                self.assertEqual(first,again)
            self.assertEqual(us_refill.plan(["A"],previous=[self.root])["targets"],[])
            with self.assertRaisesRegex(ValueError,"limits changed"):
                us_refill.capture(self.root,work,max_targets=4,per_host=2,seconds=2)

    def test_429_stops_host_without_retry(self):
        url = "https://issuer.test/news"
        from unittest.mock import Mock
        opener = Mock(side_effect=HTTPError(url,429,"limit",{"Retry-After":"180"},None))
        reader = Fetcher(self.root, Recorder("test"),opener=opener)
        with patch.object(reader,"_throttle"):
            self.assertEqual(reader._network(url)[1:],(429,"","rate limited; retry-after 180"))
            self.assertEqual(reader._network(url+"/again")[1],429)
        opener.assert_called_once()

    def test_unreadable_sibling_ledger_blocks_spend_and_allows_other_research(self):
        from d2d.us_monitor import tick
        from types import SimpleNamespace
        t=date(2026,11,4)
        model=SimpleNamespace(model_id="fixture")
        fixture={"start":str(t),"end":str(t),"mode":"replay","candidate_count":0,
                 "securities":[{"ticker":"EXM","sec":{"status":"examined"},"ir":{},"candidates":[],
                                "attempts":[],"documents_available":0}]}
        with patch("d2d.us_monitor.discover", return_value=fixture):
            tick(self.root,["EXM"],t,through=t,model=model)
        missing=str(self.root/"unavailable.sqlite")
        available=str(self.root/"healthy.sqlite")
        with contextlib.closing(sqlite3.connect(available)) as db,db:
            db.execute("CREATE TABLE model(charge INTEGER,status TEXT)")
        with contextlib.closing(sqlite3.connect(self.root/"monitor.sqlite")) as db,db:
            db.executemany("INSERT INTO research VALUES('EXM',?,?,?,'pending')",
                           [(str(t),1,missing),(str(t),2,available)])
        with patch("d2d.us_monitor.us_batch.run",return_value={"stop_reason":"idle"}) as run:
            result=tick(self.root,["EXM"],t,through=t,model=model,model_calls=5,model_tokens=5000)
        self.assertEqual(run.call_args.kwargs["slice_model_ceiling"],(0,0))
        self.assertEqual(result["unreadable_cost_ledgers"],[missing])
        self.assertEqual(result["research"]["complete"],1)

    def test_committed_source_hint_revoked_by_correction_and_delivery_restarts(self):
        db,sink = self.root/"decisions.sqlite",self.root/"consumer.sqlite"
        claim = Claim("case","EXM","2026-12-01",fields={"distribution_amount":"0.20"})
        sha = hashlib.sha256(b"fixture").hexdigest()
        rule = {"status":"VERIFIED","route_version":"test","fields":[{"field_name":"distribution_amount","status":"SUPPORTED","evidence_ids":["e"]}],
                "reason_codes":[],"security":{"resolved":True,"cik":"123"},"evidence":[{"evidence_id":"e","doc_id":"d",
                "period_scope":"EXACT","quote":"0.20 per share","span":[0,14]}],
                "documents":[{"source_type":"ISSUER","doc_id":"d","sha256":sha,"ok":True}]}
        publish(db,claim,rule,None,0,learn_route=True)
        key = claim_key(claim)
        self.assertEqual(route_hint(db,"EXM",123,as_of=claim.as_of_date)["claim_key"],key)
        self.assertIsNone(route_hint(db,"EXM",124,as_of=claim.as_of_date))
        self.assertIsNone(route_hint(db,"EXM",123,as_of="2026-11-30"))
        operate(db,"source-change",digest=sha,change="correction")
        self.assertIsNone(route_hint(db,"EXM",123,as_of=claim.as_of_date))
        with patch.object(delivery,"_ack_batch",side_effect=RuntimeError("interruption")):
            with self.assertRaises(RuntimeError):
                delivery.deliver(db,sink,"local",1)
        self.assertEqual(len(operate(db,"changes",consumer="local")),2)
        result = delivery.deliver(db,sink,"local")
        self.assertEqual((result["new_revisions"],result["replayed_revisions"]),(1,1))
        self.assertFalse(operate(db,"changes",consumer="local"))
        with contextlib.closing(sqlite3.connect(sink)) as target:
            [(rev,raw)] = target.execute("SELECT revision,payload FROM current_decision")
            self.assertEqual((rev,json.loads(raw)["status"]),(2,"REVIEW_REQUIRED"))
        self.assertEqual(delivery.deliver(db,sink,"local")["acknowledged"],0)
        # A restored, empty sink can recover even already acknowledged versions.
        self.assertEqual(delivery.deliver(db,self.root/"restored.sqlite","local")["new_revisions"],2)
        with self.assertRaises(ValueError):
            delivery.deliver(db,sink,"other")
