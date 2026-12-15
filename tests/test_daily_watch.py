import unittest
from tools.ca_daily_watch import classify_dividend_text, group_candidates
from d2d.sources.q4 import dividend_fields


class DailyWatchTests(unittest.TestCase):
    def test_q4_amount_with_parentheses(self):
        body = "declared a quarterly dividend of sixty-three cents ($0.63) per share on common stock. The record date is October 2, 2026 and payable November 2, 2026."
        f = dividend_fields(body)
        self.assertEqual(f.get("distribution_amount"), "0.63")
        self.assertEqual(f.get("record_date"), "2026-10-02")
        self.assertEqual(f.get("pay_date"), "2026-11-02")

    def test_classify_dividend_text(self):
        text = "The Board declared a quarterly dividend of $0.95 per share, payable February 10, 2027 to holders of record January 8, 2027."
        f = classify_dividend_text(text, "2026-10-27")
        self.assertEqual(f["distribution_amount"], "0.95")
        self.assertEqual(f["payment_date"], "2027-02-10")
        self.assertEqual(f["announcement_date"], "2026-10-27")

    def test_group_candidates_clusters_same_family(self):
        items = [
            {"family": "STOCK_SPLIT", "date": "2026-06-03", "doc":{"url":"a"}},
            {"family": "STOCK_SPLIT", "date": "2026-06-04", "doc":{"url":"b"}},
            {"family": "CASH_DIVIDEND", "date": "2026-06-03", "doc":{"url":"c"}},
        ]
        events = group_candidates(items)
        ev = {e["family"]: e for e in events}
        self.assertEqual(ev["STOCK_SPLIT"]["anchor"], "2026-06-03")
        self.assertEqual(len(ev["STOCK_SPLIT"]["candidates"]), 2)
        self.assertEqual(len(ev["CASH_DIVIDEND"]["candidates"]), 1)


if __name__ == "__main__":
    unittest.main()
