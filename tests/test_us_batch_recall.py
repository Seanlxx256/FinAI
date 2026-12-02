from argparse import Namespace
from unittest import TestCase

from d2d.ai.client import FixtureClient
from d2d.ai.references import ReferenceInput, REFERENCE_SCHEMA_VERSION
from implementation_handoff.us_batch_recall.replay import merge, risk_route, run_model, score, summarize


class USBatchRecallTests(TestCase):
    def test_reference_scoring_keeps_conflicts_and_counts_negative_unknown(self):
        fields = {"amount": "0.50", "record_date": "2026-06-15", "pay_date": "2026-06-24"}
        rules = [{"component": "unknown", "fields": fields}]
        label = {"component": "regular", **fields}
        ai = [{"component": "regular", "fields": {**fields, "amount": "0.5"}}]
        self.assertEqual(score({"events": [label]}, merge(rules, ai))["events"][0]["status"], "correct")
        ai[0]["fields"]["amount"] = "0.70"
        self.assertEqual(score({"events": [label]}, merge(rules, ai))["events"][0]["status"], "ambiguous")
        self.assertEqual(score({"events": []}, rules)["counts"]["unexpected_candidates"], 1)

    def test_declaration_signal_without_using_labels(self):
        case = {"batch_route": "no_rule_event", "input": {"sha256": "00000001" * 8}}
        self.assertEqual(risk_route(case, "The Board authorized a dividend of $0.50 per share."), "declaration_signal")
        self.assertIsNone(risk_route(case, "Cash dividends of $0.50 per share were paid last quarter."))

    def test_model_response_reused_and_budget_defers_other_document(self):
        client = FixtureClient([{"schema_version": REFERENCE_SCHEMA_VERSION, "events": []}])
        checkpoint = {}
        writes = []
        prepared = ReferenceInput([], "system", "user", {}, 0)
        state = (checkpoint, lambda: writes.append(dict(checkpoint)))
        args = Namespace(max_calls=1, token_budget=1000)
        one = run_model(prepared, "digest-a", client, state, args)
        self.assertEqual(one["status"], "scored")
        self.assertEqual(writes[0]["digest-a"]["status"], "in_flight")
        self.assertEqual(run_model(prepared, "digest-a", client, state, args), one)
        self.assertEqual(run_model(prepared, "digest-b", client, state, args)["status"], "deferred_by_budget")
        self.assertEqual(len(client.calls), 1)

    def test_oracle_never_reports_free_real_recovery(self):
        label = {"component": "regular", "amount": "0.50", "record_date": "2026-06-15", "pay_date": "2026-06-24"}
        case = {"events": [label]}
        alternative = score(case, [{"component": "regular", "fields": label}])
        row = {"split": "calibration", "model": {"status": "offline"},
               "scores": {"rules": score(case, []), "risk_oracle": alternative}}
        result = summarize([row], False)["all"]
        self.assertEqual(result["risk_oracle"]["recovered_events"], 1)
        self.assertIsNone(result["risk_oracle"]["reported_tokens_per_recovery"])
        self.assertEqual(result["full_ai"], {"status": "model_not_run"})
