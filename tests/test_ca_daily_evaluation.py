import unittest
from tools.evaluate_ca_daily_small import lifecycle_value_matches

class DailyEvaluationTests(unittest.TestCase):
    def test_unchanged_estimate_is_not_a_finalized_value_update(self):
        self.assertFalse(lifecycle_value_matches('amount_per_share','1.613','1.59'))
    def test_amount_formatting_is_not_a_value_change(self):
        self.assertTrue(lifecycle_value_matches('amount_per_share','2.00','2'))
        self.assertTrue(lifecycle_value_matches('amount_per_share','1.613','1.6130'))
