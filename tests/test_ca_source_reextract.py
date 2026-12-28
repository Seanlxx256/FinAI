import unittest

from d2d.ca_source_reextract import apply_source_reextract


def n(action, **fields):
    return {"action_type": action, "fields": dict(fields), "field_status": {}, "field_basis": {}, "quotes": {}}


class SourceReextractTests(unittest.TestCase):
    def test_special_cash_amount_and_tbd_par_value_override(self):
        uuu = (
            "Universal Safety Products declares a one-time special cash dividend of $1.00 per share of common stock. "
            "Common Stock, $0.01 par value. Payment date is September 25, 2025."
        )
        pred = n("SPECIAL_CASH_DIVIDEND", amount_per_share="0.01", currency="USD", ex_date="2025-09-26")
        pred["quotes"] = {"amount_per_share": "Common Stock, $0.01 par value"}
        out, changed = apply_source_reextract(pred, uuu)
        self.assertEqual(out["fields"]["amount_per_share"], "1.00")
        self.assertIn("amount_per_share", changed)
        vgas = "Board declares special cash dividend of $0.54 per share of Class A common stock."
        out, changed = apply_source_reextract(n("SPECIAL_CASH_DIVIDEND", amount_per_share=None, currency=None, ex_date="2026-12-21"), vgas)
        self.assertEqual(out["fields"]["amount_per_share"], "0.54")
        self.assertEqual(out["fields"]["currency"], "USD")
        self.assertEqual(out["field_basis"]["currency"], "symbol_derived")

    def test_buyback_ratio_only_when_missing(self):
        text = "Board approved purchase of up to 518,000 shares, representing approximately 5% of outstanding shares."
        out, changed = apply_source_reextract(n("BUYBACK_OR_TENDER", buyback_ratio=None), text)
        self.assertEqual(out["fields"]["buyback_ratio"], "approximately 5%")
        self.assertIn("buyback_ratio", changed)
        existing = n("BUYBACK_OR_TENDER", buyback_ratio="existing")
        self.assertEqual(apply_source_reextract(existing, text), (existing, []))

    def test_stock_dividend_preferred_and_100_for_1(self):
        clro = (
            "involves issuing to holders of Common Stock one share of the Company's Class A Redeemable Preferred Stock, "
            "par value $0.001 per share (the \"Class A Preferred Stock\"), for every issued and outstanding share of Common Stock."
        )
        out, changed = apply_source_reextract(n("STOCK_OR_BONUS_DIVIDEND", split_ratio="25%"), clro)
        self.assertEqual(out["fields"]["split_ratio"], "1 preferred share per 1 common share")
        self.assertIn("split_ratio", changed)
        greh = "special stock dividend of one share of restricted common stock for every 100 shares of common stock presently owned."
        out, changed = apply_source_reextract(n("STOCK_OR_BONUS_DIVIDEND", split_ratio=None), greh)
        self.assertEqual(out["fields"]["split_ratio"], "1 share per 100 shares")

    def test_spinoff_ilmn_and_sitc(self):
        ilmn = (
            "Holders of Illumina common stock will be entitled to receive one share of GRAIL common stock for every six "
            "shares of Illumina common stock held at the close of business on June 13, 2024. GRAIL is expected to begin "
            "trading regular way on the Nasdaq Global Select Market on June 25, 2024 under the ticker symbol \"GRAL.\" "
            "The distribution of at least 85.5% of the shares of common stock of GRAIL is expected to be effective June 24, 2024."
        )
        pred = n("DEMERGER_OR_SPIN_OFF", stock_rate=None, child_ticker=None, child_ccy=None,
                 child_issuance="at least 85.5% of the shares of common stock of GRAIL", ex_date=None,
                 parent_identity={"ticker": "ILMN"})
        out, changed = apply_source_reextract(pred, ilmn)
        self.assertEqual(out["fields"]["stock_rate"], {"child": 1, "parent": 6})
        self.assertEqual(out["fields"]["child_ticker"], "GRAL")
        self.assertEqual(out["fields"]["ex_date"], "2024-06-25")
        self.assertIsNone(out["fields"]["child_issuance"])
        self.assertEqual(out["field_status"]["child_issuance"], "NOT_DISCLOSED_AT_ANNOUNCEMENT")
        self.assertIn("child_issuance->NOT_DISCLOSED", changed)

        sitc = (
            "SITE Centers Announces Completion of Spin-Off of Curbline Properties Beachwood, Ohio, October 1, 2024 - "
            "SITE Centers shareholders received two shares of Curbline common stock for every one common share of SITE Centers "
            "held at the close of business on the record date of September 23, 2024."
        )
        out, changed = apply_source_reextract(n("DEMERGER_OR_SPIN_OFF", stock_rate=None, ex_date=None), sitc)
        self.assertEqual(out["fields"]["stock_rate"], {"child": 2, "parent": 1})
        self.assertEqual(out["fields"]["ex_date"], "2024-10-01")

    def test_regular_cash_post_split_amount(self):
        text = "approved the third quarter 2026 dividend on its Common Stock in the amount of $0.25 per share (or $0.125 per share post-split) to be paid on October 14, 2026."
        out, changed = apply_source_reextract(n("REGULAR_CASH_DIVIDEND", amount_per_share="0.25"), text)
        self.assertEqual(out["fields"]["amount_per_share"], "0.125")
        self.assertIn("amount_per_share", changed)

    def test_special_amount_wins_over_regular_amount_in_same_sentence(self):
        text = ("The Company announced a first quarter regular dividend of $0.25 per share and a special dividend "
                "of $0.04 per share, both payable on March 31, 2025.")
        pred = n("SPECIAL_CASH_DIVIDEND", amount_per_share="0.25", currency="USD")
        pred["quotes"] = {
            "amount_per_share": "declaration of a first quarter regular dividend of $0.25 per share and a special dividend of $0.04 per share"
        }
        out, changed = apply_source_reextract(pred, text)
        self.assertEqual(out["fields"]["amount_per_share"], "0.04")
        self.assertIn("amount_per_share", changed)
        correct = n("SPECIAL_CASH_DIVIDEND", amount_per_share="0.04", currency="USD")
        self.assertEqual(apply_source_reextract(correct, text), (correct, []))

    def test_non_target_and_no_match_unchanged(self):
        pred = n("RIGHTS_ISSUE", subscription_price=None)
        self.assertEqual(apply_source_reextract(pred, "special cash dividend of $1.00 per share"), (pred, []))
        pred = n("SPECIAL_CASH_DIVIDEND", amount_per_share="2.00", ex_date="2025-10-01")
        self.assertEqual(apply_source_reextract(pred, "no relevant phrase here"), (pred, []))


if __name__ == "__main__":
    unittest.main()
