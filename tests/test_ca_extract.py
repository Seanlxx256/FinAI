import unittest

from d2d.ca_extract import extract_ca, extract_merger, extract_spinoff, extract_split


class CaExtractTest(unittest.TestCase):
    def test_forward_split_word_ratio(self):
        text = ("announced a ten-for-one forward stock split of common stock. "
                "Trading is expected to commence on a split-adjusted basis on June 10, 2024.")
        fields = extract_split(text)
        self.assertEqual(fields["new_per_old"], {"new": 10, "old": 1})
        self.assertEqual(fields["component"], "forward")
        self.assertEqual(fields["share_class"], "COMMON")
        self.assertEqual(fields["effective_date"], "2024-06-10")

    def test_reverse_split_numeric_ratio(self):
        text = "will effect a one-for-ten (1-10) reverse split of its Common Stock."
        fields = extract_split(text)
        self.assertEqual(fields["component"], "reverse")
        self.assertEqual(fields["new_per_old"], {"new": 1, "old": 10})

    def test_split_colon_ratio(self):
        text = "split of its outstanding common stock at a ratio of 10:1"
        fields = extract_split(text)
        self.assertEqual(fields["new_per_old"], {"new": 10, "old": 1})
        self.assertEqual(fields["component"], "forward")

    def test_merger_tickers_and_cash(self):
        text = ("Cisco (NASDAQ: CSCO) intends to acquire Splunk (NASDAQ: SPLK) "
                "for $157 per share in cash.")
        fields = extract_merger(text)
        self.assertEqual(fields["acquirer_ticker"], "CSCO")
        self.assertEqual(fields["target_ticker"], "SPLK")
        self.assertEqual(fields["cash_per_share"], {"amount": "157", "currency_symbol": "$"})

    def test_spinoff_ratio_and_child(self):
        text = ("GE shareholders as of March 19, 2024 will be entitled to receive "
                "one share of GE Vernova for every four shares of GE owned.")
        fields = extract_spinoff(text)
        self.assertEqual(fields["child_name"], "GE Vernova")
        self.assertEqual(fields["child_per_parent"], {"child": 1, "parent": 4})

    def test_extract_ca_dispatches(self):
        self.assertIn("new_per_old", extract_ca("STOCK_SPLIT", "a 10:1 split of common stock"))
        self.assertIn("cash_per_share", extract_ca("MERGER", "acquired for $10 per share in cash"))
        with self.assertRaises(ValueError):
            extract_ca("CASH_DIVIDEND", "a dividend")


if __name__ == "__main__":
    unittest.main()
