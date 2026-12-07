import unittest

from d2d.ground_truth import (GROUND_TRUTH_FAMILIES, RARE_FAMILIES, RARE_WINDOW,
                              REGULAR_FAMILIES, REGULAR_WINDOW, classify,
                              event_window_date, in_window, window_for)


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

    def test_in_window_filters_by_family_date(self):
        # A dividend announced inside the 12-month regular window.
        self.assertTrue(in_window({"dates": {"announcement_date": "2026-11-02"}}, "REGULAR_DIVIDEND"))
        # INTC's 2024 dividend and MSFT's Dec-2026 announcement fall outside.
        self.assertFalse(in_window({"dates": {"announcement_date": "2024-08-01"}}, "REGULAR_DIVIDEND"))
        self.assertFalse(in_window({"dates": {"announcement_date": "2026-12-02"}}, "REGULAR_DIVIDEND"))
        # A spin-off inside the 5-year rare registry.
        self.assertTrue(in_window({"dates": {"completion_date": "2023-08-23"}}, "SPIN_OFF"))
        # AZO's 2014 merger predates the registry.
        self.assertFalse(in_window({"dates": {"completion_date": "2014-09-27"}}, "MERGER"))
        # An event with no window-relevant date is UNKNOWN, not negative.
        self.assertIsNone(in_window({"dates": {}}, "STOCK_SPLIT"))
        self.assertIsNone(event_window_date({"dates": {}}, "STOCK_SPLIT"))


if __name__ == "__main__":
    unittest.main()
