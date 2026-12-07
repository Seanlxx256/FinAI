import importlib.util
import unittest
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "build_ground_truth", Path(__file__).resolve().parents[1] / "tools" / "build_ground_truth.py")
_gt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_gt)


def _dividend():
    return {"ticker": "WFC", "event_type": "CASH_DIVIDEND", "event_id": "wfc-div-2026-11-06",
            "announcement_date": "2026-10-27", "record_date": "2026-11-06",
            "payment_date": "2026-12-01", "amount_per_share": "$0.50",
            "source_url": "https://newsroom.wf.com/x"}


class GroundTruthBuildTest(unittest.TestCase):
    def test_parse_amount(self):
        self.assertEqual(_gt.parse_amount("$0.50"), "0.50")
        self.assertEqual(_gt.parse_amount("0.73"), "0.73")
        self.assertIsNone(_gt.parse_amount(None))
        self.assertIsNone(_gt.parse_amount("n/a"))

    def test_normalize_dividend(self):
        record = _gt.normalize(_dividend())
        self.assertEqual(record["family"], "CASH_DIVIDEND")
        self.assertEqual(record["terms"], {"amount_per_share": "0.50", "currency": "USD"})
        self.assertEqual(record["dates"]["record_date"], "2026-11-06")
        self.assertEqual(record["signoff"], "pending")

    def test_normalize_merger_marker_has_no_terms(self):
        record = _gt.normalize({"ticker": "AMD", "event_type": "CASH_MERGER", "event_id": "amd-x"})
        self.assertEqual(record["family"], "CASH_MERGER")
        self.assertEqual(record["terms"], {})

    def test_align_dividend(self):
        record = _gt.normalize(_dividend())
        claim = {"record_date": "2026-11-06", "pay_date": "2026-12-01", "distribution_amount": "0.50"}
        self.assertTrue(_gt.align_dividend(record, claim))
        # Amount differs; record/pay match.
        self.assertFalse(_gt.align_dividend(record, {**claim, "distribution_amount": "0.51"}))
        # Decimal-equivalent amounts still count as equal.
        self.assertTrue(_gt.align_dividend(record, {**claim, "distribution_amount": "0.500"}))
        self.assertIsNone(_gt.align_dividend(record, {}))

    def test_latest_dividend(self):
        records = [
            {"family": "CASH_DIVIDEND", "dates": {"record_date": "2026-10-15"}},
            {"family": "CASH_DIVIDEND", "dates": {"record_date": "2026-11-06"}},
            {"family": "CASH_MERGER", "dates": {}},
        ]
        self.assertEqual(_gt.latest_dividend(records)["dates"]["record_date"], "2026-11-06")
        self.assertIsNone(_gt.latest_dividend([{"family": "CASH_MERGER", "dates": {}}]))


if __name__ == "__main__":
    unittest.main()
