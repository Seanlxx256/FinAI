import unittest
from tools.run_other_ca import evaluate, _norm_name, _norm_ratio, _norm_money


class EvaluateNormalizationTests(unittest.TestCase):
    def test_company_name_suffixes(self):
        self.assertEqual(_norm_name("Ollin Biosciences, Inc."), "ollin biosciences")
        self.assertEqual(_norm_name("Ollin Biosciences"), "ollin biosciences")

    def test_ratio_forms(self):
        self.assertEqual(_norm_ratio("10-for-1"), "10-for-1")
        self.assertEqual(_norm_ratio("ten-for-one"), "10-for-1")
        self.assertEqual(_norm_ratio("10:1"), "10-for-1")

    def test_money_forms(self):
        self.assertAlmostEqual(_norm_money("$665 million"), 665e6)
        self.assertAlmostEqual(_norm_money("$665M"), 665e6)
        self.assertAlmostEqual(_norm_money("approximately $3.5 billion"), 3.5e9)

    def test_merger_target_suffix_now_matches(self):
        hits, total, detail = evaluate("MERGER", {"disclosure_date": "2026-12-01"},
                                       {"target": "Ollin Biosciences"}, {"target": "Ollin Biosciences, Inc."})
        self.assertEqual((hits, total), (1, 1))
        self.assertTrue(detail["target"]["ok"])

    def test_money_tolerance_and_ratio(self):
        hits, total, detail = evaluate("MERGER", {"completion_date": "2024-08-09"},
                                       {"target": "Silo AI Oy", "cash_consideration": "$665 million"},
                                       {"target": "Silo AI", "cash_consideration": "$665M", "completion_date": "2024-08-09"})
        self.assertEqual(hits, total)
        hits2, total2, _ = evaluate("STOCK_SPLIT", {"announcement_date": "2022-08-05"},
                                     {"new_per_old": {"new": 3, "old": 1}},
                                     {"new_per_old": "three-for-one", "announcement_date": "2022-08-05"})
        self.assertEqual((hits2, total2), (2, 2))


if __name__ == "__main__":
    unittest.main()
