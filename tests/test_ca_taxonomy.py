import unittest

from d2d.ca_taxonomy import (
    CANONICAL_ACTION_TYPES,
    LEGACY_FAMILIES,
    PILOT_ACTION_TYPES,
    binding,
    families_for,
    is_known,
    profile_for,
)
from d2d.event_contracts import FAMILIES


class CATaxonomyTests(unittest.TestCase):
    def test_all_type_card_actions_have_a_bridge(self):
        self.assertEqual(len(CANONICAL_ACTION_TYPES), 11)
        for action in CANONICAL_ACTION_TYPES:
            self.assertTrue(is_known(action), action)
            binding(action)

    def test_legacy_families_are_unchanged(self):
        self.assertEqual(set(LEGACY_FAMILIES), set(FAMILIES))
        self.assertEqual(len(LEGACY_FAMILIES), 5)

    def test_known_mappings(self):
        self.assertEqual(families_for("REGULAR_CASH_DIVIDEND"), {"CASH_DIVIDEND"})
        self.assertEqual(families_for("STOCK_SPLIT_REVERSE"),
                         {"STOCK_SPLIT", "REVERSE_STOCK_SPLIT"})
        self.assertEqual(profile_for("STOCK_SPLIT_REVERSE"), "split")
        self.assertEqual(profile_for("DEMERGER_OR_SPIN_OFF"), "spin_off")
        self.assertEqual(profile_for("BUYBACK_OR_TENDER"), "buyback")
        self.assertEqual(profile_for("STOCK_OR_BONUS_DIVIDEND"), "stock_dividend")
        self.assertEqual(profile_for("DELISTING"), "delisting")
        self.assertEqual(profile_for("TRADING_SUSPENSION"), "trading_suspension")
        self.assertEqual(profile_for("RIGHTS_ISSUE"), "rights_issue")

    def test_pilots_are_registered(self):
        self.assertEqual(set(PILOT_ACTION_TYPES),
                         {"STOCK_SPLIT_REVERSE", "BUYBACK_OR_TENDER",
                          "DEMERGER_OR_SPIN_OFF"})

    def test_unknown_action_is_rejected(self):
        with self.assertRaises(ValueError):
            binding("not-a-real-action")


if __name__ == "__main__":
    unittest.main()
