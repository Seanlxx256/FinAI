import unittest

from d2d.ai.optimizer import OptimizationAgent


class OptimizationAgentTest(unittest.TestCase):
    def test_offline_matches_are_not_treated_as_successful_model_comparisons(self):
        agent = OptimizationAgent()
        case = {"case_id": "ONE", "ticker": "EXAMPLE", "category": "normal"}
        record = {"gap": {"trigger": True, "reasons": ["multiple_amounts"], "missing_fields": []},
                  "production_status": "VERIFIED", "shadow_status": "VERIFIED",
                  "simulated": None, "ai_evidence": []}
        agent.observe(case, record)
        agent.observe({**case, "case_id": "ONE-FIXTURE", "base_case_id": "ONE", "category": "date_error"}, record)
        report = agent.report()
        self.assertFalse(report["applied"])
        candidate = report["candidate"]
        self.assertEqual((candidate["matched_cases"], candidate["distinct_base_cases"]), (2, 1))
        self.assertEqual(candidate["real_model_evidence_cases"], 0)
        self.assertIsNone(candidate["examples"][0]["shadow_status_differs"])

    def test_grounded_model_disagreement_is_visible_and_missing_fields_are_excluded(self):
        agent = OptimizationAgent()
        case = {"case_id": "ONE", "ticker": "EXAMPLE"}
        record = {"gap": {"trigger": True, "reasons": ["multiple_amounts"], "missing_fields": []},
                  "production_status": "VERIFIED", "shadow_status": "BLOCKED",
                  "simulated": False, "ai_evidence": [{"field": "distribution_amount"}]}
        agent.observe(case, record)
        agent.observe({**case, "case_id": "TWO"},
                      {**record, "gap": {**record["gap"], "missing_fields": ["currency"]}})
        candidate = agent.report()["candidate"]
        self.assertEqual(candidate["matched_cases"], 1)
        self.assertEqual(candidate["observed_shadow_status_changes"], 1)
