import unittest

from d2d.ca_mapping import (canonical_role, is_research_status, map_status,
                            migrate_event, new_date_roles)
from d2d.event_contracts import FAMILIES


class CaMappingTest(unittest.TestCase):
    def test_verdict_statuses_map_to_themselves(self):
        for status in ("VERIFIED", "BLOCKED", "INDICATIVE"):
            self.assertEqual(map_status(status), status)
            self.assertFalse(is_research_status(status))

    def test_research_statuses_map_to_finai_semantics(self):
        self.assertEqual(map_status("LEAD_REVIEW"), "PENDING_EVIDENCE")
        self.assertEqual(map_status("SOURCE_SUPPORTED"), "PENDING_EVIDENCE")
        self.assertEqual(map_status("AWAITING_VERIFICATION"), "REVIEW_REQUIRED")
        for status in ("LEAD_REVIEW", "SOURCE_SUPPORTED", "AWAITING_VERIFICATION"):
            self.assertTrue(is_research_status(status))

    def test_unknown_status_rejected(self):
        with self.assertRaises(ValueError):
            map_status("NOPE")

    def test_new_date_roles_are_those_finai_lacks(self):
        added = new_date_roles()
        self.assertIn("legal_effective_date", added)
        self.assertIn("completion_date", added)
        self.assertNotIn("record_date", added)

    def test_canonical_role_applies_aliases(self):
        self.assertEqual(canonical_role("payment_date"), "pay_date")
        self.assertEqual(canonical_role("amount"), "amount_per_share")
        self.assertEqual(canonical_role("ex_date"), "ex_date")

    def test_migrate_event_maps_route_status_and_terms(self):
        migrated = migrate_event({
            "ticker": "NVDA", "route": "FORWARD_SPLIT", "status": "SOURCE_SUPPORTED",
            "event_id": "nvda-split", "fields": {"amount": "0.27", "split_ratio": {"new": 10, "old": 1}},
        })
        self.assertEqual(migrated["family"], "STOCK_SPLIT")
        self.assertEqual(migrated["status"], "PENDING_EVIDENCE")
        self.assertEqual(migrated["original_status"], "SOURCE_SUPPORTED")
        self.assertTrue(migrated["research_status"])
        self.assertEqual(migrated["terms"]["amount_per_share"], "0.27")
        self.assertEqual(migrated["source_event_id"], "nvda-split")

    def test_migrate_event_rejects_unknown_family(self):
        with self.assertRaises(ValueError):
            migrate_event({"ticker": "X", "route": "BUYBACK", "status": "VERIFIED"})

    def test_route_to_family_covers_all_teammate_routes(self):
        from d2d.ca_mapping import ROUTE_TO_FAMILY
        for family in ROUTE_TO_FAMILY.values():
            self.assertIn(family, FAMILIES)


if __name__ == "__main__":
    unittest.main()
