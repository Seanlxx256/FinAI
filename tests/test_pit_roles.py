import unittest
from tools.run_other_ca import _field_matches
from tools.run_ca_pit import evaluate_pit


class PitFieldRoleTests(unittest.TestCase):
    def test_bilingual_description_match(self):
        self.assertTrue(_field_matches("description", "获授权回购额度 $750,000,000",
                                       "The Board authorized an additional share repurchase of up to $750 million."))
        self.assertTrue(_field_matches("description", "披露回购计划于 2026-01 终止",
                                       "The Share Repurchase Program was terminated in January 2026."))
        self.assertFalse(_field_matches("description", "获授权回购额度 $750,000,000",
                                        "The company declared a quarterly dividend."))

    def test_late_disclosed_cash_excluded_from_pit(self):
        ev = {"id": "amzn-onem-20230222", "family": "MERGER",
              "dates": {"completion_date": "2023-02-22"},
              "terms": {"cash_consideration": "Approximately $3.5 billion, net of cash acquired",
                        "target": "1Life Healthcare, Inc. (One Medical)"}}
        fields = {"target": "One Medical", "cash_consideration": "$3.9 billion"}
        s = evaluate_pit(ev, fields, "MERGER", "2022-07-22", 60, [])
        self.assertTrue(s["pit_pass"])
        self.assertEqual(s["pit_expected"], ["target"])
        self.assertEqual(s["late_disclosed_fields"], ["cash_consideration"])
        self.assertFalse(s["full_pass"])

    def test_late_disclosed_azo_target_only(self):
        ev = {"id": "azo-imc-20140927", "family": "MERGER",
              "dates": {"completion_date": "2014-09-27"},
              "terms": {"cash_consideration": "$75.7 million, net of cash",
                        "target": "Interamerican Motor Corporation"}}
        fields = {"target": "Interamerican Motor Corporation"}
        s = evaluate_pit(ev, fields, "MERGER", "2014-09-02", 60, [])
        self.assertTrue(s["pit_pass"])
        self.assertEqual(s["pit_expected"], ["target"])
        self.assertEqual(s["late_disclosed_fields"], ["cash_consideration"])


if __name__ == "__main__":
    unittest.main()
