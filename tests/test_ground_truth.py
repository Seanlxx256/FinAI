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
        self.assertEqual(record["terms"], {"amount_per_share": "0.50"})
        self.assertEqual(record["dates"]["record_date"], "2026-11-06")
        self.assertEqual(record["signoff"], "pending")

    def test_normalize_merger_marker_has_no_terms(self):
        record = _gt.normalize({"ticker": "AMD", "event_type": "CASH_MERGER", "event_id": "amd-x"})
        self.assertEqual(record["family"], "CASH_MERGER")
        self.assertEqual(record["terms"], {})

    def test_identifier_suffix_does_not_supply_a_date(self):
        marker = {"ticker": "EXM", "event_type": "CASH_MERGER", "event_id": "exm-20260401"}
        pending = _gt.normalize({**marker, "fields": {"state": "Pending", "completion_date": "2026-04-01",
                                                       "disclosure_date": "2026-04-01"}})
        self.assertEqual(pending["dates"], {"disclosure_date": "2026-04-01"})
        self.assertEqual(pending["terms"]["transaction_status"], "pending")
        self.assertEqual(_gt.normalize(marker)["dates"], {})
        completed = _gt.normalize({**marker, "fields": {"state": "Completed", "completion_date": "2026-04-02"}})
        self.assertEqual(completed["dates"], {"completion_date": "2026-04-02"})

    def test_publication_and_board_approval_are_distinct(self):
        row = _gt.normalize({**_dividend(), "announcement_date": "2026-10-28",
                             "board_approval_date": "2026-10-27", "public_date": "2026-10-30"})
        self.assertEqual(row["dates"]["announcement_date"], "2026-10-28")
        self.assertEqual(row["dates"]["board_approval_date"], "2026-10-27")
        self.assertEqual(row["source"]["public_date"], "2026-10-30")

    def test_align_dividend(self):
        record = _gt.normalize(_dividend())
        claim = {"record_date": "2026-11-06", "pay_date": "2026-12-01", "distribution_amount": "0.50"}
        self.assertTrue(_gt.align_dividend(record, claim))
        # Amount differs; record/pay match.
        self.assertFalse(_gt.align_dividend(record, {**claim, "distribution_amount": "0.51"}))
        # Decimal-equivalent amounts still count as equal.
        self.assertTrue(_gt.align_dividend(record, {**claim, "distribution_amount": "0.500"}))
        self.assertIsNone(_gt.align_dividend(record, {}))
        # A different record date is a different period, not a comparable conflict.
        self.assertIsNone(_gt.align_dividend(record, {**claim, "record_date": "2026-11-07"}))

    def test_parse_finai_terms(self):
        parsed = _gt.parse_finai_terms("现金派息", "每股 $0.98，登记 2027-02-18，支付 2027-03-11")
        self.assertEqual(parsed, {"amount_per_share": "0.98",
                                  "record_date": "2027-02-18", "payment_date": "2027-03-11"})
        self.assertIsNone(_gt.parse_finai_terms("股份回购授权", "获授权回购额度 $750,000,000"))

    def test_from_finai_stock_dividend_and_buyback(self):
        dividend = _gt.from_finai_stock({
            "ticker": "MSFT", "types": "现金派息", "disclosed": "2026-12-02",
            "terms": "每股 $0.98，登记 2027-02-18，支付 2027-03-11",
            "urls": ["https://news.microsoft.com/x"],
        })
        self.assertEqual(dividend["family"], "CASH_DIVIDEND")
        self.assertEqual(dividend["terms"]["amount_per_share"], "0.98")
        self.assertEqual(dividend["dates"]["record_date"], "2027-02-18")
        buyback = _gt.from_finai_stock({
            "ticker": "BURL", "types": "股份回购授权", "disclosed": "2026-11-24",
            "terms": "获授权回购额度 $750,000,000", "urls": ["https://burl/x"],
        })
        self.assertEqual(buyback["family"], "OUT_OF_SCOPE")
        self.assertNotIn("amount_per_share", buyback["terms"])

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
