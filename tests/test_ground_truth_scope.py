import unittest

from d2d.ground_truth import (GROUND_TRUTH_FAMILIES, RARE_FAMILIES, RARE_WINDOW,
                              REGULAR_FAMILIES, REGULAR_WINDOW, classify, window_for)


class GroundTruthScopeTest(unittest.TestCase):
    def test_classify_dividend_by_component(self):
        self.assertEqual(classify("CASH_DIVIDEND"), "REGULAR_DIVIDEND")
        self.assertEqual(classify("CASH_DIVIDEND", "special"), "SPECIAL_DIVIDEND")
        self.assertEqual(classify("CASH_DIVIDEND", "supplemental"), "SPECIAL_DIVIDEND")
        self.assertEqual(classify("CASH_DIVIDEND", "return_of_capital"), "RETURN_OF_CAPITAL")

    def test_classify_merger_split_and_unknown(self):
        self.assertEqual(classify("CASH_MERGER"), "MERGER")
        self.assertEqual(classify("STOCK_SPLIT"), "STOCK_SPLIT")
        # Buyback-authorization/termination rows don't map to a clean target type.
        self.assertEqual(classify("OUT_OF_SCOPE"), "OTHER_CORPORATE_ACTION")

    def test_windows_are_ordered(self):
        self.assertLess(REGULAR_WINDOW[0], REGULAR_WINDOW[1])
        self.assertLess(RARE_WINDOW[0], RARE_WINDOW[1])

    def test_window_for(self):
        self.assertEqual(window_for("REGULAR_DIVIDEND"), "regular")
        self.assertEqual(window_for("MERGER"), "rare")

    def test_families_partition(self):
        self.assertEqual(set(REGULAR_FAMILIES) | set(RARE_FAMILIES),
                         set(GROUND_TRUTH_FAMILIES) - {"OTHER_CORPORATE_ACTION"})


if __name__ == "__main__":
    unittest.main()
