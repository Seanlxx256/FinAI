"""Safety regressions for the US pilot's operational entry points."""
from datetime import date
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from d2d.ai.client import FixtureClient
from d2d.ai.shared_client import SharedClient
from d2d.decision_ops import operate, overview
from d2d.model import Claim
from d2d.publication import claim_key, publish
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
