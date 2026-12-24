import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from d2d.ca_official_policy import approved_url, document_issues, field_issues
from d2d.ca_official_discovery import make_document, receipt, ReplayDiscovery, OfficialDiscovery
from d2d.ca_workflow import assess_sweep, connect, run_sweep, latest_events
from d2d.ca_workflow_extract import extract_documents
from d2d.ca_workflow_evaluation import evaluate_announcements, evaluate_followup

ROOT=Path(__file__).resolve().parents[1]
POLICY={"version":"test-v1","required_sources":["sec"],"issuers":{"TEST":{"name":"Test Company","cik":"0000000001","market":"US","currency":"USD","approved_hosts":["ir.test.example"]}}}


def doc(text="Test Company declares a dividend of $2.00 per share. Holders of record September 23, 2025 will be paid September 30, 2025.",published="2025-09-11",suffix="a"):
    return make_document(ticker="TEST",url=f"https://www.sec.gov/Archives/edgar/data/1/{suffix}.htm",raw=text.encode(),published_at=published)


def proposal(document,fields):
    text=document["text"]
    return dict(action_type="SPECIAL_CASH_DIVIDEND",fields=fields,
                field_evidence={k:dict(document_id=document["document_id"],quote=text,span=[0,len(text)],status="PRESENT") for k in fields})


def complete_proposal(document,fields):
    p=proposal(document,fields)
    p["field_evidence"]["currency"].update(status="DERIVED",derivation={"rule_id":"us_symbol_currency_v1"})
    return p


class PolicyTests(unittest.TestCase):
    def test_error_pages_and_pdf_are_not_parsed_as_disclosures(self):
        for raw in (b"%PDF"+b" abc"*40,b"SEC information "*15+b"Your Request Originates from an Undeclared Automated Tool"):
            d=make_document(ticker="TEST",url="https://www.sec.gov/a.htm",raw=raw,published_at="2025-09-11")
            self.assertFalse(d["parse_complete"])

    def test_live_source_failure_cannot_be_complete_empty(self):
        with tempfile.TemporaryDirectory() as directory:
            adapter=OfficialDiscovery(directory,user_agent="CA workflow test contact@example.invalid")
            with patch.object(adapter,"fetch",side_effect=RuntimeError("request_budget_exhausted")):
                documents,checks=adapter.discover("TEST","2025-09-11","2025-09-11",POLICY)
        result=assess_sweep(["sec"],checks,pending=0,announcements=0,updates=0)
        self.assertEqual(documents,[])
        self.assertEqual(result["coverage_state"],"UNAVAILABLE")
        self.assertTrue(checks[0]["budget_exhausted"])
        self.assertIn("retry",result["message"])

    def test_exact_official_hosts_and_no_mirror_redirect(self):
        self.assertTrue(approved_url("https://www.sec.gov/a","TEST",POLICY))
        self.assertTrue(approved_url("https://ir.test.example/a","TEST",POLICY))
        for url in ("http://www.sec.gov/a","https://sec.gov.evil.example/a","https://mirror.example/a"):
            self.assertFalse(approved_url(url,"TEST",POLICY))
        d=doc();d["actual_url"]="https://mirror.example/a"
        self.assertIn("non_official_or_unapproved_redirect",document_issues(d,"TEST","2025-09-11",POLICY))

    def test_future_unknown_intraday_and_hash_change_rejected(self):
        d=doc()
        self.assertIn("after_cutoff_or_unknown_publication_time",document_issues(d,"TEST","2025-09-10",POLICY))
        self.assertIn("after_cutoff_or_unknown_publication_time",document_issues(d,"TEST","2025-09-11T12:00:00-04:00",POLICY))
        d["text"]+=" altered"
        self.assertIn("text_snapshot_hash_mismatch",document_issues(d,"TEST","2025-09-11",POLICY))

    def test_quote_presence_does_not_prove_value_or_date_role(self):
        d=doc();binding=proposal(d,{"amount_per_share":"999"})["field_evidence"]["amount_per_share"]
        self.assertIn("amount_value_not_supported",field_issues("amount_per_share","999",binding,{d["document_id"]:d},"TEST","2025-09-11",POLICY))
        self.assertIn("unsupported_field_role",field_issues("ex_date","2025-09-30",binding,{d["document_id"]:d},"TEST","2025-09-11",POLICY))
        binding["span"]=[-2,100]
        self.assertIn("invalid_quote_span",field_issues("amount_per_share","2",binding,{d["document_id"]:d},"TEST","2025-09-11",POLICY))

    def test_unverified_derivation_cannot_self_approve(self):
        d=doc();binding=proposal(d,{"ex_date":"2025-09-23"})["field_evidence"]["ex_date"]
        binding.update(status="DERIVED",derivation={"rule_id":"made_up","inputs":["x"],"verified":True})
        self.assertIn("unverified_derivation",field_issues("ex_date","2025-09-23",binding,{d["document_id"]:d},"TEST","2025-09-11",POLICY))


class DailyTests(unittest.TestCase):
    def setUp(self):self.db=connect(":memory:")
    def tearDown(self):self.db.close()
    def run_one(self,day,documents=None,extractor=None,checks=None,sweep_id=None):
        return run_sweep(self.db,ticker="TEST",cutoff=day,documents=documents or [],
                         checks=checks if checks is not None else [receipt("sec")],policy=POLICY,
                         extractor=extractor or (lambda **_:[]),sweep_id=sweep_id)

    def test_valid_empty_is_scoped_not_event_failure(self):
        r=self.run_one("2025-09-11")
        self.assertEqual(r["coverage_state"],"COMPLETE")
        self.assertEqual(r["disclosure_result"],"NO_NEW_DISCLOSURE_IN_SCOPE")
        self.assertIn("configured scope",r["message"])

    def test_partial_empty_does_not_advance_watermark(self):
        check=receipt("sec");check.update(success=False,window_complete=False)
        r=self.run_one("2025-09-11",checks=[check])
        self.assertNotEqual(r["coverage_state"],"COMPLETE")
        self.assertEqual(self.db.execute("SELECT count(*) FROM source_watermark").fetchone()[0],0)

    def test_new_disclosure_no_change_and_empty_preserve_open_event(self):
        fields={"amount_per_share":"2.00","record_date":"2025-09-23","payment_date":"2025-09-30"}
        extract=lambda **kw:[proposal(kw["documents"][0],fields)]
        first=self.run_one("2025-09-11",[doc()],extract)
        self.assertEqual(first["event_updates"],1)
        event=latest_events(self.db)[0]
        empty=self.run_one("2025-09-12")
        self.assertEqual(latest_events(self.db)[0]["version"],event["version"])
        self.assertEqual(latest_events(self.db)[0]["followup_status"],"OPEN_REVIEW")
        same=doc(published="2025-09-13",suffix="b")
        r=self.run_one("2025-09-13",[same],extract)
        self.assertEqual(r["disclosure_result"],"NEW_DISCLOSURE_NO_FIELD_CHANGE")
        self.assertEqual(latest_events(self.db)[0]["version"],1)

    def test_complete_semantic_conflict_is_warning_not_review(self):
        text=("Test Company declares a special cash dividend of $2.00 per share. "
              "Holders of record September 23, 2025 will be paid September 30, 2025. "
              "The ex-dividend date is October 1, 2025.")
        d=doc(text=text)
        fields={"amount_per_share":"2.00","currency":"USD","ex_date":"2025-10-01",
                "record_date":"2025-09-23","payment_date":"2025-09-30",
                "issuer_identity":{"ticker":"TEST","cik":"0000000001","name":"Test Company"}}
        def extract(**kw):
            p=complete_proposal(kw["documents"][0],fields)
            p["semantic_conflicts"]=["rule_model_conflict"]
            p["raw_prediction"]={"confidence":{"level":"MEDIUM"}}
            return [p]
        self.run_one("2025-09-11",[d],extract)
        event=latest_events(self.db)[0]
        self.assertIsNone(event.get("review_status"))
        self.assertNotIn("review_reasons",event)
        self.assertIn("rule_model_conflict",event.get("review_warnings",[]))
        self.assertTrue(event["downstream_ready"])

    def test_low_confidence_complete_event_stays_in_review(self):
        text=("Test Company declares a special cash dividend of $2.00 per share. "
              "Holders of record September 23, 2025 will be paid September 30, 2025. "
              "The ex-dividend date is October 1, 2025.")
        d=doc(text=text)
        fields={"amount_per_share":"2.00","currency":"USD","ex_date":"2025-10-01",
                "record_date":"2025-09-23","payment_date":"2025-09-30",
                "issuer_identity":{"ticker":"TEST","cik":"0000000001","name":"Test Company"}}
        def extract(**kw):
            p=complete_proposal(kw["documents"][0],fields)
            p["semantic_conflicts"]=["rule_model_conflict"]
            p["raw_prediction"]={"confidence":{"level":"LOW"}}
            return [p]
        self.run_one("2025-09-11",[d],extract)
        event=latest_events(self.db)[0]
        self.assertEqual(event["review_status"],"PENDING_REVIEW")
        self.assertIn("low_confidence",event["review_reasons"])
        self.assertFalse(event["downstream_ready"])

    def test_resolved_semantic_review_clears_when_field_arrives(self):
        base=("Test Company declares a special cash dividend of $2.00 per share. "
              "Holders of record September 23, 2025 will be paid September 30, 2025.")
        first=doc(text=base,published="2025-09-11",suffix="first")
        second=doc(text=base+" The ex-dividend date is October 1, 2025.",
                   published="2025-09-16",suffix="second")
        fields={"amount_per_share":"2.00","currency":"USD",
                "record_date":"2025-09-23","payment_date":"2025-09-30",
                "issuer_identity":{"ticker":"TEST","cik":"0000000001","name":"Test Company"}}
        def extract_first(**kw):
            p=complete_proposal(kw["documents"][0],fields)
            p["semantic_conflicts"]=["rule_model_conflict"]
            return [p]
        def extract_second(**kw):
            return [complete_proposal(kw["documents"][0],{**fields,"ex_date":"2025-10-01"})]
        self.run_one("2025-09-11",[first],extract_first)
        before=latest_events(self.db)[0]
        self.assertEqual(before["review_status"],"PENDING_REVIEW")
        self.assertIn("missing_required_fields",before["review_reasons"])
        self.run_one("2025-09-16",[second],extract_second)
        after=latest_events(self.db)[0]
        self.assertIsNone(after.get("review_status"))
        self.assertNotIn("missing_required_fields",after.get("review_reasons",[]))
        self.assertIn("rule_model_conflict",after.get("review_warnings",[]))
        self.assertTrue(after["downstream_ready"])

    def test_overlap_idempotence_and_late_observation_separate(self):
        d=doc();fields={"record_date":"2025-09-23","payment_date":"2025-09-30"}
        extract=lambda **kw:[proposal(kw["documents"][0],fields)]
        one=self.run_one("2025-09-11",[d],extract,sweep_id="fixed")
        self.assertEqual(self.run_one("2025-09-11",[d],extract,sweep_id="fixed"),one)
        self.run_one("2025-09-12",[d],extract)
        self.run_one("2025-09-13",[d],extract)
        self.assertEqual(self.db.execute("SELECT count(*) FROM late_discovery").fetchone()[0],0)
        self.run_one("2025-09-14",[doc(suffix="late")],extract)
        self.assertEqual(self.db.execute("SELECT count(*) FROM late_discovery").fetchone()[0],1)

    def test_candidate_without_reliable_event_anchor_is_held(self):
        fields={"record_date":"2025-09-23","payment_date":"2025-09-30"}
        self.run_one("2025-09-11",[doc()],lambda **kw:[proposal(kw["documents"][0],fields)])
        r=self.run_one("2025-09-12",[doc(published="2025-09-12",suffix="ambiguous")],lambda **kw:[proposal(kw["documents"][0],{"amount_per_share":"2.00"})])
        self.assertEqual(r["disclosure_result"],"PENDING_REVIEW")
        self.assertEqual(len(latest_events(self.db)),1)

    def test_past_sweep_cannot_rewrite_history(self):
        self.run_one("2025-09-12")
        with self.assertRaises(ValueError):self.run_one("2025-09-11")


class BGSFIntegrationTests(unittest.TestCase):
    def test_ambiguous_candidates_are_not_selected_by_gt_value_hits(self):
        gt=json.loads((ROOT/"data/ca-announcement-groundtruth-v3-review.json").read_text(encoding="utf-8"))
        ref=next(r for r in gt["references"] if r["review_status"]=="source_reviewed")
        predictions=[dict(action_type=ref["action_type"],fields={}),dict(action_type=ref["action_type"],fields={"amount_per_share":"2.00"})]
        score=evaluate_announcements([ref],[dict(ticker=ref["ticker"],cutoff=ref["announcement_date"],accepted_predictions=predictions)])
        self.assertEqual(score["rows"][0]["matching_status"],"AMBIGUOUS_REQUIRES_REVIEW")
        self.assertEqual(score["rows"][0]["completeness_group"],"C")

    def test_independent_announcements_and_daily_replay_are_separate(self):
        policy=json.loads((ROOT/"data/ca-workflow-v3/official-policy.example.json").read_text(encoding="utf-8"))
        adapter=ReplayDiscovery(ROOT/"data/ca-workflow-v3/fixtures/manifest.json")
        extract=lambda **kw:extract_documents(**kw,policy=policy)
        independent=[]
        for cutoff in ("2025-09-11","2025-09-16"):
            db=connect(":memory:");docs,checks=adapter.discover("BGSF",cutoff,cutoff,policy)
            independent.append(run_sweep(db,ticker="BGSF",cutoff=cutoff,documents=docs,checks=checks,policy=policy,extractor=extract));db.close()
        gt=json.loads((ROOT/"data/ca-announcement-groundtruth-v3-review.json").read_text(encoding="utf-8"))
        scored=evaluate_announcements(gt["references"],independent)
        self.assertEqual([r["completeness_group"] for r in scored["rows"]],["B","A"])
        self.assertEqual((scored["total_reference_count"],scored["pending_gt_review"],scored["operational_excluded"]),(203,175,20))
        self.assertEqual(scored["source_reviewed_not_run"],6)
        db=connect(":memory:");sweeps=[]
        for number in range(11,17):
            cutoff=f"2025-09-{number:02d}";docs,checks=adapter.discover("BGSF",cutoff,cutoff,policy)
            sweeps.append(run_sweep(db,ticker="BGSF",cutoff=cutoff,documents=docs,checks=checks,policy=policy,extractor=extract))
            if number<16:
                event=latest_events(db)[0]
                self.assertNotIn("ex_date",event["fields"])
                self.assertEqual(event["followup_status"],"OPEN_REVIEW")
        events=latest_events(db);self.assertEqual(len(events),1)
        self.assertEqual(events[0]["version"],2)
        self.assertEqual(events[0]["fields"]["ex_date"],"2025-10-01")
        initial=json.loads(db.execute("SELECT payload FROM event_version WHERE version=1").fetchone()[0])
        self.assertNotIn("ex_date",initial["fields"])
        lifecycle=json.loads((ROOT/"data/ca-lifecycle-groundtruth-v1.json").read_text(encoding="utf-8"))
        report=evaluate_followup(lifecycle["events"],sweeps,events)
        self.assertEqual((report["initial_complete"],report["final_complete"]),(0,1))
        self.assertEqual(report["rows"][0]["detection_delay_days"],[0])
        db.close()

    def test_runtime_does_not_import_gt_and_old_gt_hash_is_preserved(self):
        gt=json.loads((ROOT/"data/ca-announcement-groundtruth-v3-review.json").read_text(encoding="utf-8"))
        original=(ROOT/gt["source_gt"]).read_bytes()
        self.assertEqual(hashlib.sha256(original).hexdigest(),gt["source_gt_sha256"])
        import ast
        for name in ("d2d/ca_workflow.py","d2d/ca_workflow_extract.py","d2d/ca_official_discovery.py","tools/run_ca_workflow.py"):
            text=(ROOT/name).read_text(encoding="utf-8")
            for node in ast.walk(ast.parse(text)):
                if isinstance(node,ast.ImportFrom):self.assertNotIn("evaluation",node.module or "")
            self.assertNotIn("groundtruth-v3",text)


if __name__=="__main__":unittest.main()
