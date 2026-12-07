"""Safety regressions for the US pilot's operational entry points."""
from datetime import date
from contextlib import closing
import json
from pathlib import Path
import tempfile
import unittest
import sqlite3
from unittest.mock import patch

from d2d.ai.client import FixtureClient
from d2d.ai.shared_client import SharedClient
from d2d.decision_ops import operate, overview, human_decision, transition_history
from d2d.model import Claim
from d2d.publication import claim_key, publish, read_current
from d2d.us_monitor import tick


class Operations(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_source_revisions_freeze_and_delivery(self):
        path = self.root / "decisions.sqlite"
        digest = "a"*64
        claim = Claim("one","AAPL","2026-12-01",fields={"amount":"0.20"},
                      provenance={"source_record":{"source":"vendor","id":"row","revision":1}})
        rule = {"status":"VERIFIED","route_version":"fixture","fields":[],"reason_codes":[],
                "evidence":[],"documents":[{"doc_id":"one","sha256":digest}]}
        key = claim_key(claim)
        publish(path,claim,rule,None,0)
        claim.fields["amount"] = "0.25"
        with self.assertRaises(ValueError):
            publish(path,claim,rule,None,1)
        claim.provenance["source_record"]["revision"] = 2
        self.assertEqual(claim_key(claim),key)
        publish(path,claim,rule,None,1)
        for _ in range(2):
            operate(path,"source-change",digest=digest,change="cancelled")
        self.assertEqual(overview(path)[0]["status"],"REVIEW_REQUIRED")
        self.assertEqual(overview(path)[0]["revision"],3)
        self.assertEqual(len(operate(path,"changes",consumer="books")),3)
        operate(path,"ack",key=key,revision=1,consumer="books")
        self.assertEqual(len(operate(path,"changes",consumer="books")),2)
        self.assertEqual(len(operate(path,"changes",consumer="other")),3)

    def test_human_decision_updates_status_and_preserves_transition(self):
        import os
        import pwd
        path = self.root / "decisions.sqlite"
        claim = Claim("one","AAPL","2026-12-01",fields={"amount":"0.20"})
        rule = {"status":"INDICATIVE","route_version":"fixture","fields":[],"reason_codes":[],
                "evidence":[],"documents":[]}
        key = claim_key(claim)
        publish(path,claim,rule,None,0)
        self.assertEqual(read_current(path,key)["status"],"INDICATIVE")
        reviewer = pwd.getpwuid(os.geteuid()).pw_name
        roster = self.root / "reviewers.json"
        roster.write_text(json.dumps([reviewer]))
        roster.chmod(0o600)
        updated = human_decision(path, claim, "VERIFIED", reviewer, "Confirmed against the issuer 8-K")
        self.assertEqual(updated["status"], "VERIFIED")
        self.assertEqual(read_current(path, key)["status"], "VERIFIED")
        history = transition_history(path, claim)
        self.assertEqual([h["status"] for h in history], ["INDICATIVE", "VERIFIED"])
        self.assertEqual(history[1]["transition"]["from"], "INDICATIVE")
        self.assertEqual(history[1]["transition"]["to"], "VERIFIED")
        self.assertEqual(history[1]["transition"]["reviewer"], reviewer)
        # A no-op decision and an unauthorized reviewer must both be rejected.
        with self.assertRaisesRegex(ValueError, "must change the current status"):
            human_decision(path, claim, "VERIFIED", reviewer, "already verified")
        with self.assertRaisesRegex(ValueError, "not an enrolled reviewer"):
            human_decision(path, claim, "BLOCKED", "someone-else", "nope")


    def test_monitor_resumes_without_duplicate_window(self):
        def discover(fetcher, tickers, start, end, **kwargs):
            return {"start":str(start),"end":str(end),"mode":"live","candidate_count":0,
                    "securities":[{"ticker":tickers[0],"sec":{"status":"examined"},"ir":{},
                                   "candidates":[],"attempts":[],"documents_available":0}]}
        with patch("d2d.us_monitor.discover", side_effect=discover) as calls:
            for _ in range(2):
                status = tick(self.root,["AAPL"],date(2026,11,4),through=date(2026,11,5))
        self.assertEqual(calls.call_count,2)
        self.assertEqual(status["windows"],{"examined_configured_scope":2})

    def test_shared_provider_reservation_survives_restart(self):
        provider = FixtureClient(["{}"])
        path = self.root / "usage.sqlite"
        args = dict(system="read",user="snapshot",max_output_tokens=8,timeout=1)
        self.assertTrue(SharedClient(path,provider,1,512).complete(**args).ok)
        client = SharedClient(path,provider,1,512)
        self.assertTrue(client.complete(**args).ok)
        self.assertTrue(client.complete(**dict(args,user="second document")).skipped)
        self.assertEqual(sum(x["calls"] for x in client.usage()),1)

    def test_monitor_reuses_seed_and_journal_after_navigation_limit(self):
        day=date(2026,11,4)
        captures=[]
        def discover(fetcher,tickers,start,end,**kwargs):
            return {"start":str(start),"end":str(end),"mode":"live","candidate_count":0,
                    "securities":[{"ticker":tickers[0],"sec":{"status":"examined"},"ir":{},
                                   "candidates":[],"attempts":[]}]}
        def search(seed,**kwargs):
            captures.append(dict(kwargs,seed=seed))
            kwargs['db_path'].touch()
            state='waiting_sources' if kwargs['continue_search'] else 'ready'
            row=dict(seed['securities'][0],research_agent=dict(actions=1,coverage_complete=False,
                     stop='navigation_budget',continuation=dict(state=state,frontier=[])))
            return dict(seed,securities=[row])
        with patch('d2d.us_monitor.discover',side_effect=discover) as initial,patch('d2d.us_monitor.research_window',side_effect=search):
            self.assertEqual(tick(self.root,['AAPL'],day,through=day,max_jobs=1)['windows'],{'continuation_ready':1})
            with closing(sqlite3.connect(self.root/'monitor.sqlite')) as db, db:
                db.execute('UPDATE job SET due=0')
            self.assertEqual(tick(self.root,['AAPL'],day,through=day,max_jobs=1)['windows'],{'waiting_sources':1})
        self.assertEqual(initial.call_count,1)
        self.assertTrue(captures[1]['continue_search'])
        self.assertEqual(captures[0]['seed'],captures[1]['seed'])
        self.assertEqual(captures[0]['db_path'],captures[1]['db_path'])

    def test_monitor_uses_the_discovery_transports_and_a_shared_openai_budget(self):
        class Provider(FixtureClient):
            def web_search_client(self):
                return FixtureClient([])

        day = date(2026,11,4)
        seed = dict(start="2026-11-03",end="2026-11-04",candidate_count=0,securities=[
            dict(ticker="AAPL",sec={"status":"examined"},ir={},candidates=[],attempts=[])])
        with patch('d2d.us_monitor.discover',return_value=seed), \
             patch('d2d.us_monitor.research_window',return_value=seed) as work:
            tick(self.root,['AAPL'],day,through=day,model=Provider([]),model_calls=4,model_tokens=32_000,
                 web_search='openai')
        kwargs = work.call_args.kwargs
        self.assertEqual(kwargs['identity_fetcher'].allowed_hosts,{'www.nasdaq.com','www.nyse.com'})
        self.assertEqual(kwargs['sec_fetcher'].cache_dir,kwargs['evidence_cache'])
        self.assertEqual(kwargs['model'].path,kwargs['web_model'].path)
        self.assertEqual(kwargs['web_model'].tokens,16_000)
        self.assertIsNotNone(kwargs['sibling_fetcher_factory'])

    def test_source_wait_remains_active_after_three_attempts_and_configuration_change_wakes_it(self):
        day=date(2026,11,4)
        def discover(fetcher,tickers,start,end,**kwargs):
            return {"start":str(start),"end":str(end),"mode":"live","candidate_count":0,
                    "securities":[{"ticker":tickers[0],"sec":{"status":"submissions_unavailable"},
                                   "ir":{},"candidates":[],"attempts":[]}]}
        with patch('d2d.us_monitor.discover',side_effect=discover) as initial:
            for _ in range(4):
                self.assertEqual(tick(self.root,['AAPL'],day,through=day,max_jobs=1,research_policy='baseline')['windows'],
                                 {'waiting_sources':1})
                with closing(sqlite3.connect(self.root/'monitor.sqlite')) as db, db:
                    self.assertGreater(db.execute('SELECT due FROM job').fetchone()[0],0)
                    db.execute('UPDATE job SET due=0')
            with closing(sqlite3.connect(self.root/'monitor.sqlite')) as db, db:
                db.execute('UPDATE job SET due=?',(2**40,))
            self.assertEqual(tick(self.root,['AAPL'],day,through=day,max_jobs=1,research_policy='baseline')['windows'],
                             {'waiting_sources':1})
            self.assertEqual(initial.call_count,4)
            tick(self.root,['AAPL'],day,through=day,max_jobs=1,research_policy='baseline',
                 registry={'AAPL':{'ir_home':'https://investor.example.com/'}})
            self.assertEqual(initial.call_count,5)
