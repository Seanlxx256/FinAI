import unittest
from d2d import pit_contract as pc


class PitContractTests(unittest.TestCase):
    def test_task_anchor_uses_only_announcement_or_disclosure(self):
        ev = {"id": "x", "dates": {"announcement_date": "2024-05-22", "completion_date": "2024-06-10"}}
        self.assertEqual(pc.task_anchor(ev), ("2024-05-22", "announcement_date", "gt_announcement"))
        ev2 = {"id": "x", "dates": {"completion_date": "2024-06-10"}}
        self.assertEqual(pc.task_anchor(ev2, {"x": {"announcement_date": "2024-05-22"}}),
                         ("2024-05-22", "announcement_date", "overlay"))
        self.assertEqual(pc.task_anchor(ev2, {}), (None, None, "missing"))

    def test_future_fields_excluded_from_pit(self):
        self.assertEqual(pc.field_phase("MERGER", "completion_date"), "confirmation")
        self.assertEqual(pc.field_phase("MERGER", "target"), "announced")
        self.assertEqual(pc.field_phase("SPIN_OFF", "child_ticker"), "confirmation")
        self.assertEqual(pc.field_phase("SPIN_OFF", "parent_ticker"), "announced")
        self.assertEqual(pc.field_phase("STOCK_SPLIT", "effective_date"), "announced")
        self.assertEqual(pc.field_phase("OTHER_CORPORATE_ACTION", "description"), "announced")

    def test_split_expected(self):
        ev = {"family": "MERGER"}
        announced, confirmation = pc.split_expected(ev, {"target": {}, "cash_consideration": {}, "completion_date": {}})
        self.assertEqual(announced, ["cash_consideration", "target"])
        self.assertEqual(confirmation, ["completion_date"])
        ev2 = {"family": "SPIN_OFF"}
        announced, confirmation = pc.split_expected(ev2, {"parent_ticker": {}, "child_ticker": {}, "completion_date": {}})
        self.assertEqual(announced, ["parent_ticker"])
        self.assertEqual(confirmation, ["child_ticker", "completion_date"])


if __name__ == "__main__":
    unittest.main()
