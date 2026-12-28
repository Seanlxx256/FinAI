import unittest
from tools.run_canada_dividends import score_fields


class CanadaRunnerScoreTests(unittest.TestCase):
    def test_core_and_all_pass(self):
        expected = {"announcement_date": "2026-11-05", "amount_per_share": 0.4375,
                    "record_date": "2026-12-15", "payment_date": "2027-01-15", "ex_date": "2026-12-15"}
        got = dict(expected)
        s = score_fields(expected, got)
        self.assertTrue(s["core_pass"])
        self.assertTrue(s["all_pass"])
        self.assertEqual(s["missing"], [])

    def test_announcement_mismatch_keeps_core_pass(self):
        expected = {"announcement_date": "2026-10-21", "amount_per_share": 0.385,
                    "record_date": "2026-11-05", "payment_date": "2026-11-19"}
        got = {"announcement_date": "2026-11-05", "amount_per_share": 0.385,
               "record_date": "2026-11-05", "payment_date": "2026-11-19"}
        s = score_fields(expected, got)
        self.assertTrue(s["core_pass"])
        self.assertFalse(s["all_pass"])
        self.assertEqual(s["missing"], ["announcement_date"])

    def test_missing_amount_fails_core(self):
        expected = {"announcement_date": "2026-12-03", "amount_per_share": 1.16,
                    "record_date": "2027-01-08", "payment_date": "2027-01-31"}
        got = {"announcement_date": "2026-12-03", "record_date": "2027-01-08", "payment_date": "2027-01-31"}
        s = score_fields(expected, got)
        self.assertFalse(s["core_pass"])
        self.assertIn("amount_per_share", s["missing"])


if __name__ == "__main__":
    unittest.main()
