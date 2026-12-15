import unittest
from tools.canada_dividend_evidence import parse_dividend, dateline


class CanadaEvidenceParserTests(unittest.TestCase):
    def test_common_dividend_with_annualized_wording(self):
        tmx = {"dividendAmount": "1", "dividendPayDate": "2027-03-01 00:00:00.0"}
        text = ("Enbridge declares dividend increase. The dividend will be increased by 3.1% from $0.97 to $1.00 "
                "per common share, commencing with the dividend payable on March 1, 2027, to shareholders of record "
                "on February 16, 2027. Annualized $4.00 per share.")
        got = parse_dividend(text, tmx)
        self.assertTrue(got)
        self.assertEqual(got["amount"], 1.0)
        self.assertEqual(got["record"], "2027-02-16")
        self.assertEqual(got["pay"], "2027-03-01")

    def test_preference_dates_do_not_hijack_common_dividend(self):
        tmx = {"dividendAmount": "1.27", "dividendPayDate": "2027-01-28 00:00:00.0"}
        text = ("CIBC announced a quarterly dividend of $1.27 per share on common shares, payable on January 28, 2027 "
                "$0.3418125 per share on First Preference Shares, Series K, payable on January 28, 2027.")
        got = parse_dividend(text, tmx)
        self.assertTrue(got)
        self.assertEqual(got["amount"], 1.27)

    def test_dateline_ignores_future_quarter_end(self):
        text = ("CIBC Increases Dividends for the Quarter Ending January 31, 2027. TORONTO, December 3, 2026 - "
                "CIBC announced today that its Board of Directors declared a quarterly dividend of $1.27 per share.")
        self.assertEqual(dateline(text, "2026-12-03"), "2026-12-03")


if __name__ == "__main__":
    unittest.main()
