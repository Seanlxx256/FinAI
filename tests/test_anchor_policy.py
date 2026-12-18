import unittest

from tools.run_other_ca import benchmark_anchor


class AnchorPolicyTests(unittest.TestCase):
    def test_task_known_dates_are_clean(self):
        value, key, leaked = benchmark_anchor({"dates": {"announcement_date": "2026-06-03"}})
        self.assertEqual((value, key, leaked), ("2026-06-03", "announcement_date", False))
        value, key, leaked = benchmark_anchor({"dates": {"disclosure_date": "2026-12-01"}})
        self.assertEqual((value, key, leaked), ("2026-12-01", "disclosure_date", False))

    def test_answer_side_dates_are_flagged_leaked(self):
        for key, value in (("completion_date", "2024-04-01"), ("effective_date", "2024-06-10"),
                           ("scheduled_trade_date", "2022-06-06"), ("distribution_date", "2022-07-15")):
            got_value, got_key, leaked = benchmark_anchor({"dates": {key: value}})
            self.assertEqual(got_value, value)
            self.assertEqual(got_key, key)
            self.assertTrue(leaked, key)

    def test_announcement_wins_over_answer_dates(self):
        got = benchmark_anchor({"dates": {"completion_date": "2023-11-22", "announcement_date": "2022-05-26"}})
        self.assertEqual(got, ("2022-05-26", "announcement_date", False))

    def test_no_dates(self):
        self.assertEqual(benchmark_anchor({"dates": {}}), (None, None, False))


if __name__ == "__main__":
    unittest.main()
