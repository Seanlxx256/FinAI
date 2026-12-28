import unittest

from d2d.ca_benchmark import field_matches


class StockRateEquivalenceTests(unittest.TestCase):
    def test_dict_shapes_and_short_forms(self):
        self.assertTrue(field_matches("stock_rate", {"new": 1, "old": 2}, "1:2"))
        self.assertTrue(field_matches("stock_rate", {"child": 1, "parent": 6}, "1-for-6"))
        self.assertTrue(field_matches("stock_rate", "1:2", {"new": 1, "old": 2}))
        self.assertTrue(field_matches("stock_rate", {"new": 1, "old": 2}, {"child": 1, "parent": 2}))

    def test_narrative_ratio(self):
        self.assertTrue(field_matches(
            "stock_rate", {"new": 1, "old": 4},
            "1 share of Solstice common stock for every 4 shares of Honeywell common stock"))
        self.assertTrue(field_matches(
            "stock_rate", {"child": 1, "parent": 1},
            "one share of Axiom common stock for every Flex ordinary share"))

    def test_wrong_ratio_and_percent_are_not_accepted(self):
        self.assertFalse(field_matches("stock_rate", {"new": 1, "old": 2}, "1:4"))
        self.assertFalse(field_matches("stock_rate", {"new": 1, "old": 2}, "80.1%"))
        self.assertFalse(field_matches("stock_rate", {"new": 1, "old": 2}, "one share for every three shares"))


if __name__ == "__main__":
    unittest.main()
