import unittest

from d2d.event_contracts import ALIASES, FAMILIES, REQUIRED, normalize, validate


class EventContractsTest(unittest.TestCase):
    def test_families_and_required_are_aligned(self):
        self.assertEqual(len(FAMILIES), 5)
        self.assertEqual(set(REQUIRED), set(FAMILIES))

    def test_normalize_applies_aliases_and_drops_nones(self):
        self.assertEqual(
            normalize({"payment_date": "2026-11-16", "amount": "0.27", "ex_date": None}),
            {"pay_date": "2026-11-16", "amount_per_share": "0.27"},
        )

    def test_cash_dividend_verified_when_complete(self):
        result = validate("CASH_DIVIDEND", {
            "announcement_date": "2026-11-02", "ex_date": "2026-11-12",
            "record_date": "2026-11-12", "pay_date": "2026-11-16",
            "amount_per_share": "0.27", "currency": "USD",
        })
        self.assertTrue(result["verified"])
        self.assertEqual(result["missing"], [])
        self.assertEqual(result["conflicts"], [])

    def test_cash_dividend_rejects_announcement_after_record(self):
        result = validate("CASH_DIVIDEND", {
            "announcement_date": "2026-11-13", "record_date": "2026-11-12",
            "pay_date": "2026-11-16", "amount_per_share": "0.27", "currency": "USD",
        })
        self.assertIn("announcement_date", result["conflicts"])
        self.assertFalse(result["verified"])

    def test_forward_split_needs_ratio_above_one(self):
        ok = validate("STOCK_SPLIT", {"market_date": "2026-06-10",
                                      "split_ratio": {"new": 10, "old": 1},
                                      "share_class": "COMMON"})
        self.assertTrue(ok["verified"])
        wrong = validate("STOCK_SPLIT", {"market_date": "2026-06-10",
                                         "split_ratio": {"new": 1, "old": 10},
                                         "share_class": "COMMON"})
        self.assertIn("split_ratio", wrong["conflicts"])

    def test_reverse_split_needs_ratio_below_one(self):
        ok = validate("REVERSE_STOCK_SPLIT", {"market_date": "2026-08-23",
                                              "split_ratio": {"new": 1, "old": 10},
                                              "share_class": "COMMON"})
        self.assertTrue(ok["verified"])
        wrong = validate("REVERSE_STOCK_SPLIT", {"market_date": "2026-08-23",
                                                 "split_ratio": {"new": 10, "old": 1},
                                                 "share_class": "COMMON"})
        self.assertIn("split_ratio", wrong["conflicts"])

    def test_unknown_family_rejected(self):
        with self.assertRaises(ValueError):
            validate("BUYBACK", {})


if __name__ == "__main__":
    unittest.main()
