import unittest

from d2d.ca_agent import build_engine_prompt, parse_engine_response
from d2d.ca_engine_benchmark import (
    evaluate_engine_dataset,
    evaluate_engine_reference,
    validate_reference_required_fields,
)


class EngineAgentPromptTest(unittest.TestCase):
    def test_engine_prompt_uses_us_required_fields_without_franking(self):
        prompt = build_engine_prompt(
            "TEST", "2025-01-01",
            [{"form": "8-K", "filed": "2025-01-01", "url": "https://www.sec.gov/x", "text": "doc"}],
        )
        self.assertIn("amount_per_share", prompt)
        self.assertIn("issuer_identity", prompt)
        self.assertIn("child_issuance", prompt)
        self.assertIn("NOT_APPLICABLE", prompt)
        self.assertNotIn("franking", prompt)
        self.assertIn("Ticker: TEST", prompt)
        self.assertIn("Announcement date: 2025-01-01", prompt)

    def test_engine_parser_extracts_status_and_quotes(self):
        text = (
            '{"events": [{"action_type": "REGULAR_CASH_DIVIDEND", "fields": {'
            '"amount_per_share": {"value": "0.50", "status": "PRESENT", "quote": "dividend of $0.50"},'
            '"ex_date": {"value": null, "status": "NOT_DISCLOSED_AT_ANNOUNCEMENT"},'
            '"issuer_identity": {"value": {"ticker": "TEST"}, "status": "PRESENT"}'
            '}}]}'
        )
        events = parse_engine_response(text)
        self.assertEqual(len(events), 1)
        event = events[0]
        self.assertEqual(event["fields"]["amount_per_share"], "0.50")
        self.assertEqual(event["fields"]["ex_date"], None)
        self.assertEqual(event["field_status"]["ex_date"], "NOT_DISCLOSED_AT_ANNOUNCEMENT")
        self.assertEqual(event["quotes"]["amount_per_share"], "dividend of $0.50")


class EngineEvaluatorTest(unittest.TestCase):
    def _ref(self):
        return {
            "reference_id": "r1", "action_type": "REGULAR_CASH_DIVIDEND",
            "engine_fields": {
                "amount_per_share": {"value": "0.50", "status": "PRESENT"},
                "currency": {"value": "USD", "status": "PRESENT"},
                "ex_date": {"value": None, "status": "NOT_DISCLOSED_AT_ANNOUNCEMENT"},
                "issuer_identity": {"value": {"ticker": "TEST", "name": "Test Inc.", "cik": "0000000001"},
                                    "status": "PRESENT"},
            },
        }

    def test_engine_evaluator_counts_present_fields_and_missing_status(self):
        ref = self._ref()
        result = evaluate_engine_reference(ref, [{
            "action_type": "REGULAR_CASH_DIVIDEND",
            "fields": {"amount_per_share": "0.50", "currency": "USD",
                       "issuer_identity": "TEST"},
            "field_status": {"amount_per_share": "PRESENT", "currency": "PRESENT",
                             "issuer_identity": "PRESENT"},
        }])
        self.assertEqual(result["value_hits"], 3)
        self.assertEqual(result["value_total"], 3)
        self.assertEqual(result["status_total"], 4)
        self.assertEqual(result["status_hits"], 4)
        self.assertEqual(result["fabricated_fields"], 0)

    def test_engine_evaluator_flags_fabricated_missing_value(self):
        ref = self._ref()
        result = evaluate_engine_reference(ref, [{
            "action_type": "REGULAR_CASH_DIVIDEND",
            "fields": {"amount_per_share": "0.50", "currency": "USD",
                       "ex_date": "2025-01-02", "issuer_identity": "TEST"},
            "field_status": {"ex_date": "PRESENT"},
        }])
        self.assertEqual(result["fabricated_fields"], 1)
        self.assertLess(result["status_hits"], result["status_total"])

    def test_engine_evaluator_flags_missing_and_unknown_gt_required_fields(self):
        bad_ref = {
            "reference_id": "r-bad",
            "action_type": "REGULAR_CASH_DIVIDEND",
            "engine_fields": {
                "amount_per_share": {"value": "0.50", "status": "PRESENT"},
                "bogus_field": {"value": "x", "status": "PRESENT"},
            },
        }
        schema = validate_reference_required_fields(bad_ref)
        self.assertTrue(any("missing_required_in_engine_fields" in i for i in schema["schema_issues"]))
        self.assertTrue(any("unknown_fields_in_engine_fields:bogus_field" in i for i in schema["schema_issues"]))
        res = evaluate_engine_dataset([bad_ref], {"r-bad": []})
        self.assertFalse(res["schema_validation"]["valid"])
        self.assertEqual(res["schema_validation"]["issue_rows"], 1)
        # Spurious bogus_field must NOT be scored
        self.assertNotIn("bogus_field", res["rows"][0]["fields"])
        with self.assertRaises(ValueError):
            evaluate_engine_reference(bad_ref, [], strict_schema=True)


if __name__ == "__main__":
    unittest.main()
