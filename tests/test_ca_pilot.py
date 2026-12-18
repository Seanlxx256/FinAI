import unittest

from d2d.ca_pilot import (
    extract_buyback,
    normalize_buyback_fields,
    normalize_spinoff_fields,
    normalize_split_fields,
)


class CAPilotTests(unittest.TestCase):
    def test_split_mapping(self):
        fields = normalize_split_fields({
            "new_per_old": {"new": 10, "old": 1},
            "component": "forward",
            "share_class": "COMMON",
        })
        self.assertEqual(fields["split_ratio"], {"new": 10, "old": 1})
        self.assertEqual(fields["split_ratio_direction"], "10-for-1")
        self.assertEqual(fields["direction"], "forward")

    def test_reverse_split_direction(self):
        fields = normalize_split_fields({
            "split_ratio": {"new": 1, "old": 10},
            "component": "reverse",
        })
        self.assertEqual(fields["direction"], "reverse")
        self.assertEqual(fields["split_ratio_direction"], "1-for-10")

    def test_spinoff_mapping(self):
        fields = normalize_spinoff_fields({
            "child_name": "SpinCo Inc.",
            "child_per_parent": {"child": 1, "parent": 4},
            "record_date": "2026-03-01",
        }, parent="Parent Inc.")
        self.assertEqual(fields["parent"], "Parent Inc.")
        self.assertEqual(fields["subsidiary"], "SpinCo Inc.")
        self.assertEqual(fields["distribution_ratio"], {"child": 1, "parent": 4})
        self.assertEqual(fields["distribution_ratio_basis"], "child_per_parent")

    def test_buyback_authorization(self):
        fields = extract_buyback(
            "The Board authorized a share repurchase program of up to $5.0 billion. "
            "The program has no expiration date.")
        self.assertEqual(fields["event_stage"], "authorization")
        self.assertEqual(fields["authorization_amount"], "5000000000.0")
        self.assertEqual(fields["currency"], "USD")
        self.assertEqual(fields["program_term"], "no_expiration")

    def test_buyback_tender(self):
        fields = extract_buyback(
            "The company commenced a tender offer to purchase up to 10 million shares "
            "at a price of $25.00 to $30.00 per share, expiring on December 31, 2026.")
        self.assertEqual(fields["event_stage"], "tender")
        self.assertEqual(fields["buyback_method"], "tender")
        self.assertEqual(fields["price_range"], {"min": "25.00", "max": "30.00"})
        self.assertEqual(fields["expiration_date"], "2026-12-31")

    def test_buyback_aliases(self):
        fields = normalize_buyback_fields({
            "method": "open_market",
            "price_range": "$10 to $12",
        })
        self.assertEqual(fields["buyback_method"], "open_market")
        self.assertEqual(fields["price_range"], {"min": "10", "max": "12"})


if __name__ == "__main__":
    unittest.main()
