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


class CanadaAmountWordingTests(unittest.TestCase):
    def test_td_fully_paid_common_share_wording(self):
        from tools.canada_dividend_evidence import parse_dividend
        txt = ("TORONTO – December 3, 2026 - The Toronto-Dominion Bank today announced that a dividend in an amount of "
               "one dollar and sixteen cents ($1.16) per fully paid common share in the capital stock of the Bank has been "
               "declared for the quarter ending January 31, 2027, payable on and after January 31, 2027, to shareholders of "
               "record at the close of business on January 8, 2027.")
        got = parse_dividend(txt, {"dividendAmount": "1.16", "dividendPayDate": "2027-01-31"})
        self.assertTrue(got)
        self.assertEqual((got["amount"], got["record"], got["pay"]), (1.16, "2027-01-08", "2027-01-31"))


class CanadaTickerAndEntityTests(unittest.TestCase):
    def test_tsx_us_ticker_overrides(self):
        from tools.canada_dividend_evidence import SEC_TICKER_OVERRIDE
        self.assertEqual(SEC_TICKER_OVERRIDE.get("CNR"), "CNI")   # Canadian National Railway
        self.assertEqual(SEC_TICKER_OVERRIDE.get("T"), "TU")      # Telus (not AT&T)
        self.assertEqual(SEC_TICKER_OVERRIDE.get("PPL"), "PBA")   # Pembina (not PPL Corp)

    def test_numeric_entity_dates_and_cdollar_amount(self):
        from tools.canada_dividend_evidence import parse_dividend
        txt = ("CALGARY, ALBERTA – NOVEMBER 5, 2026 – Canadian Natural Resources Limited announces that its Board of "
               "Directors has declared a quarterly cash dividend on its common shares of C$0.625 (sixty-two and one half "
               "cents). The dividend will be payable on January 5,&#160;2027 to shareholders of record at the close of "
               "business on December 15, 2026.")
        got = parse_dividend(txt, {"dividendAmount": "0.625", "dividendPayDate": "2027-01-05"})
        self.assertTrue(got)
        self.assertEqual((got["amount"], got["record"], got["pay"]), (0.625, "2026-12-15", "2027-01-05"))


class CanadaOfficialLeadParsingTests(unittest.TestCase):
    def test_forward_date_binding_ignores_older_dividend_on_page(self):
        from tools.canada_dividend_evidence import parse_dividend
        txt = ("Royal Bank of Canada Declares Dividends May 30, 2024 Royal Bank of Canada announced today that its board of "
               "directors has declared an increase to its quarterly common share dividend of four cents, or three per cent, "
               "to $1.42 per share, payable on and after August 23, 2024, to common shareholders of record at the close of "
               "business on July 25, 2024. Royal Bank of Canada Declares Dividends December 3, 2026 Royal Bank of Canada "
               "(TSX: RY) (NYSE: RY) announced today that its board of directors has declared an increase to its quarterly "
               "common share dividend of 13 cents, or seven per cent, to $1.89 per share, payable on or after February 24, "
               "2027, to common shareholders of record at the close of business on January 26, 2027.")
        got = parse_dividend(txt, {"dividendAmount": "1.89", "dividendPayDate": "2027-02-24"})
        self.assertTrue(got)
        self.assertEqual((got["amount"], got["record"], got["pay"]), (1.89, "2027-01-26", "2027-02-24"))
