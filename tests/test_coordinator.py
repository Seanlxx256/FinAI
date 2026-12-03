from concurrent.futures import ThreadPoolExecutor
from threading import Event
from dataclasses import asdict
from datetime import date
import sqlite3
from pathlib import Path
import contextlib
import io
import json
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import cli
from d2d.ai.client import FixtureClient
from d2d.ai.chunks import select_chunks
from d2d.ai.shadow import run_shadow
from d2d.coordinator import REVIEW_REQUIRED, coordinate, has_escalation, list_escalations
from d2d.publication import claim_key, export_current, publish, read_current
from d2d.extract import extract_from_document
from d2d.model import Security, VerificationResult
from d2d.verify import verify
from test_ai_shadow import DOC_TEXT, good_payload, make_claim, make_doc


class CoordinatorTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = self.root / "escalations.sqlite"
        self.claim = make_claim()
        self.sec = Security(ticker="AAPL", name="Apple Inc.", resolved=True)
        self.rule_doc = make_doc()
        self.ai_doc = make_doc(DOC_TEXT.replace("$0.27", "$0.30"), "otherdoc002")
        self.ai_doc.url = "https://ir.test/second-release"
        self.ai_doc.sha256 = "b" * 64
        self.docs = [self.rule_doc, self.ai_doc]
        self.raws = [(self.rule_doc, extract_from_document(self.rule_doc, self.claim.fields))]
        result = verify(self.claim, self.sec, self.docs, self.raws)
        self.assertEqual(result["status"].value, "VERIFIED")
        self.rule = {"status": result["status"], "reason_codes": result["reasons"], "route_version": "test",
                     "fields": [asdict(f) for f in result["fields"]],
                     "evidence": [asdict(e) for e in result["evidence"]],
                     "documents": [asdict(d) for d in self.docs]}

    def shadow(self, *, valid=True):
        chunks = select_chunks(self.ai_doc.text, self.ai_doc.doc_id)
        templates = [{**chunk, "text": chunk["text"].replace("$0.30", "$0.27")} for chunk in chunks]
        payload = good_payload(self.ai_doc, templates)
        amount = payload["events"][0]["amount_raw"]
        amount["quote"] = amount["quote"].replace("$0.27", "$0.30")
        amount["value"] = "0.30" if valid else "3.00"
        return run_shadow(self.claim, self.sec, self.docs, self.raws, production_status="VERIFIED",
                          enabled=True, client=FixtureClient([payload]), priority_ids=[self.ai_doc.doc_id])

    def test_unsubstantiated_model_output_does_not_create_a_dispute(self):
        shadow = self.shadow(valid=False)
        self.assertIn("invalid_output", shadow["skipped_reasons"])
        self.assertEqual(coordinate(self.db, self.claim, self.rule, shadow)["status"], "VERIFIED")
        self.assertEqual(list_escalations(self.db), [])

    def test_open_dispute_survives_duplicate_and_rules_only_rerun(self):
        shadow = self.shadow()
        self.assertEqual(shadow["shadow_status"], "BLOCKED")
        current = coordinate(self.db, self.claim, self.rule, shadow)
        self.assertEqual(current["status"], REVIEW_REQUIRED)
        self.assertEqual(coordinate(self.db, self.claim, self.rule, shadow), current)
        self.assertEqual(coordinate(self.db, self.claim, self.rule), current)
        [review] = list_escalations(self.db)
        self.assertEqual(review["status"], REVIEW_REQUIRED)
        self.assertEqual(review["finding"]["field_differences"][0]["field"], "distribution_amount")
        self.assertTrue(any(e["sha256"] == "b" * 64 for e in review["shadow"]["ai_evidence"]))
        with contextlib.redirect_stdout(io.StringIO()) as output:
            cli.cmd_review_escalations(type("Args", (), {"db": self.db}))
        self.assertEqual(json.loads(output.getvalue())["escalations"][0]["id"], review["id"])

    def test_late_worker_cannot_replace_frozen_publication_or_export(self):
        key = claim_key(self.claim)
        started, resume = Event(), Event()
        out = self.root / "result.json"

        def late_worker():
            self.assertIsNone(read_current(self.db, key))
            started.set()
            self.assertTrue(resume.wait(5))
            publish(self.db, self.claim, self.rule, None, 0)
            return export_current(self.db, key, out)

        with ThreadPoolExecutor(max_workers=1) as workers:
            late = workers.submit(late_worker)
            self.assertTrue(started.wait(5))
            try:
                held = publish(self.db, self.claim, self.rule, self.shadow(), 0)
            finally:
                resume.set()
            self.assertEqual(late.result(), held)
        self.assertEqual(json.loads(out.read_text()), read_current(self.db, key))
        self.assertEqual(held["coordination"]["revision"], 1)
        self.assertEqual(held["status"], REVIEW_REQUIRED)

    def test_committed_version_survives_failed_export_and_stale_retry(self):
        key = claim_key(self.claim)
        first = publish(self.db, self.claim, self.rule, None, 0)
        out = self.root / "result.json"
        with patch("d2d.publication.os.replace", side_effect=OSError("export interrupted")):
            with self.assertRaises(OSError):
                export_current(self.db, key, out)
        self.assertFalse(out.exists())
        self.assertEqual(read_current(self.db, key), first)
        next_rule = dict(self.rule, status="BLOCKED")
        second = publish(self.db, self.claim, next_rule, None, 1)
        self.assertEqual(second["coordination"]["revision"], 2)
        self.assertEqual(publish(self.db, self.claim, self.rule, None, 1), second)
        self.assertEqual(publish(self.db, self.claim, next_rule, None, 2), second)
        self.assertEqual(export_current(self.db, key, out), second)
        with contextlib.closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM claim_publication").fetchone()[0], 2)
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("DELETE FROM claim_publication")

    def test_new_dispute_from_stale_worker_still_freezes(self):
        publish(self.db, self.claim, self.rule, None, 0)
        held = publish(self.db, self.claim, self.rule, self.shadow(), 0)
        self.assertEqual(held["coordination"]["revision"], 2)
        self.assertEqual(held["status"], REVIEW_REQUIRED)
        self.claim.case_id += "-alias"
        self.assertEqual(read_current(self.db, claim_key(self.claim)), held)

    def test_success_sample_requires_comparable_amount_and_date_or_human(self):
        from d2d.review_policy import success_sample
        selected = success_sample("0"*64, "VERIFIED")
        self.assertTrue(selected["selected"])
        self.assertFalse(success_sample("0"*7+"1"+"0"*56, "VERIFIED")["selected"])
        self.assertFalse(success_sample("0"*64, "BLOCKED")["selected"])
        shadow = {"shadow_status":"VERIFIED","required_review":True,"success_sample":selected,
                  "ai_evidence":[], "shadow_fields":[], "skipped_reasons":["shared_budget_exhausted"]}
        state = coordinate(self.db,self.claim,self.rule,shadow)
        self.assertEqual(state["status"], REVIEW_REQUIRED)
        [ticket] = list_escalations(self.db)
        self.assertEqual(ticket["finding"]["reasons"], ["shared_budget_exhausted"])
        self.assertEqual(ticket["shadow"]["success_sample"], selected)
        shadow["skipped_reasons"] = []
        for field in ("distribution_amount","record_date"):
            matched = next(f for f in self.rule["fields"] if f["field_name"] == field)
            shadow["shadow_fields"].append(dict(matched, evidence_ids=[field]))
            shadow["ai_evidence"].append({"evidence_id":field,"doc_id":self.rule_doc.doc_id,"field":field,"sha256":self.rule_doc.sha256,
                                          "quote":"fixture","span":[1,8]})
            result = coordinate(self.root/(field+".sqlite"),self.claim,self.rule,shadow)
            self.assertEqual(result["status"], REVIEW_REQUIRED if field == "distribution_amount" else "VERIFIED")

    def test_conflicting_fields_escalate_even_when_verdicts_match(self):
        shadow = self.shadow()
        # A preexisting block can hide a newly contradictory evidenced field.
        self.rule["status"] = "BLOCKED"
        result = coordinate(self.db, self.claim, self.rule, shadow)
        self.assertEqual(result["status"], REVIEW_REQUIRED)

    def test_early_payment_blocks_even_when_claim_and_announcement_agree(self):
        self.claim.fields["pay_date"] = date(2026, 11, 10)
        doc = make_doc(DOC_TEXT.replace("November 16", "November 10"))
        result = verify(self.claim, self.sec, [doc], [(doc, extract_from_document(doc, self.claim.fields))])
        self.assertEqual(result["diagnostics"]["blocking_checks"], ["date_role_semantics"])
        self.assertEqual(result["status"].value, "BLOCKED")

    def test_renamed_claim_keeps_hold_without_duplicate_ticket(self):
        shadow = self.shadow()
        held = coordinate(self.db, self.claim, self.rule, shadow)
        self.claim.case_id += "-alias"
        self.assertTrue(has_escalation(self.db, self.claim))
        self.assertEqual(coordinate(self.db, self.claim, self.rule, shadow), held)
        self.claim.fields["pay_date"] = date(2026, 12, 16)
        self.assertFalse(has_escalation(self.db, self.claim))

    def test_legacy_hold_is_visible_before_any_write(self):
        held = coordinate(self.db, self.claim, self.rule, self.shadow())
        with contextlib.closing(sqlite3.connect(self.db)) as db:
            payload = db.execute("SELECT payload FROM escalation").fetchone()[0]
        old = self.root / "v1.sqlite"
        with contextlib.closing(sqlite3.connect(old)) as db, db:
            db.execute("CREATE TABLE escalation(id TEXT PRIMARY KEY,claim_key TEXT,raised_at TEXT,payload TEXT)")
            db.execute("INSERT INTO escalation VALUES ('old-ticket','old-case-hash','2026',?)", (payload,))
        self.claim.case_id += "-reimport"
        self.assertTrue(has_escalation(old, self.claim))
        current = coordinate(old, self.claim, self.rule)
        self.assertEqual(current["status"], REVIEW_REQUIRED)
        self.assertEqual(current["claim_key"], held["claim_key"])
        self.assertEqual(current["escalation_ids"], ["old-ticket"])
        self.assertEqual(list_escalations(old)[0]["claim_key"], held["claim_key"])

    def test_cli_exposes_only_current_held_status_after_rerun(self):
        checked = verify(self.claim, self.sec, self.docs, self.raws)
        rule = VerificationResult(
            case_id=self.claim.case_id, route_version="test", status=checked["status"],
            reason_codes=checked["reasons"], security=self.sec, fields=checked["fields"],
            evidence=checked["evidence"], documents=self.docs, attempts=[],
            elapsed_ms=0, started_at="", finished_at="")
        args = SimpleNamespace(live_model=True, model_env=None, mode="replay", case=None,
                               ticker=self.claim.ticker, as_of=self.claim.as_of_date,
                               route="test", no_learn=False)
        router = Mock()
        router.run.return_value = rule
        shadow = self.shadow()
        with (patch.object(cli, "RUNS", self.root),
              patch.object(cli, "_configured_model", return_value=object()),
              patch.object(cli, "build_claim", return_value=(self.claim, {})),
              patch.object(cli, "make_router", return_value=router),
              patch("d2d.ai.shadow.run_shadow", return_value=shadow),
              contextlib.redirect_stdout(io.StringIO())):
            cli.cmd_run(args)
            args.live_model = False
            cli.cmd_run(args)
        saved = json.loads((self.root / "single" / f"{self.claim.case_id}__test.json").read_text())
        self.assertEqual(saved["status"], REVIEW_REQUIRED)
        self.assertEqual(saved["fields"], [])
        self.assertEqual(saved["evidence"], [])
        self.assertFalse(router.run.call_args.kwargs["learn"])
