import unittest

from d2d.ca_rights_reextract import apply_rights_reextract, extract_rights_fields


def _pred(**fields):
    return {"action_type": "RIGHTS_ISSUE", "fields": fields, "field_status": {}, "field_basis": {}, "quotes": {}}


class RightsReextractTests(unittest.TestCase):
    def test_price_tbd_clears_wrong_preferred_preference_price(self):
        text = (
            "The Company will distribute to each holder of the Company's common stock as of March 6, 2024 "
            "one transferable subscription right to purchase shares of the Company's common stock at a price to be "
            "determined prior to commencement of the rights offering. There is a preference of $0.001 per share of "
            "Preferred Stock and an issue price of $1,000 per share."
        )
        pred = _pred(subscription_price="$0.001", subscription_ratio=None, currency="USD")
        out, changed = apply_rights_reextract(pred, text)
        self.assertIsNone(out["fields"]["subscription_price"])
        self.assertEqual(out["field_status"]["subscription_price"], "NOT_DISCLOSED_AT_ANNOUNCEMENT")
        self.assertEqual(out["fields"]["subscription_ratio"], "1 right per 1 common share")
        self.assertEqual(out["fields"]["currency"], "USD")
        self.assertIn("subscription_ratio", changed)
        self.assertIn("subscription_price->NOT_DISCLOSED", changed)

    def test_one_right_per_share_and_whole_share_price(self):
        text = (
            "The Company will distribute to each holder of common stock as of March 6, 2024, one transferable "
            "subscription right to purchase 0.2858 shares of common stock at a price of $0.70 per whole share."
        )
        out, _ = apply_rights_reextract(_pred(subscription_price="$1.00", subscription_ratio="0.2858 shares per right", currency="USD"), text)
        self.assertEqual(out["fields"]["subscription_price"], "0.70")
        self.assertEqual(out["fields"]["subscription_ratio"], "1 right per 1 common share")
        self.assertEqual(out["field_basis"]["subscription_price"], "explicit")

    def test_five_rights_per_share_and_currency_from_offering_amount(self):
        text = (
            "The rights offering entitles stockholders as of the Record Date to one subscription right for each share "
            "of Company common stock. Under the terms of the subscription rights offering, five (5) subscription rights "
            "can be exercised to purchase one (1) share of common stock. The subscription price has yet to be determined. "
            "The offering is expected to raise approximately $25 million."
        )
        out, _ = apply_rights_reextract(_pred(subscription_price=None, subscription_ratio="1 right per 1 common share", currency=None), text)
        self.assertEqual(out["fields"]["subscription_ratio"], "5 rights per 1 common share")
        self.assertEqual(out["fields"]["currency"], "USD")
        self.assertEqual(out["field_basis"]["currency"], "symbol_derived")
        self.assertEqual(out["field_status"]["currency"], "DERIVED")

    def test_basic_right_plus_over_subscription(self):
        text = (
            "Holders of the Company's voting common stock will receive subscription rights that will consist of one "
            "basic subscription right and an over-subscription privilege. The subscription price is to be determined."
        )
        out, _ = apply_rights_reextract(_pred(subscription_ratio="1 right per 1 common share", currency=None), text)
        self.assertEqual(out["fields"]["subscription_ratio"], "one basic right plus over-subscription")

    def test_participating_warrant_ratio_and_unit_price(self):
        text = (
            "Record Date Holders received one Right for each share of Common Stock and each Participating Warrant. "
            "Each whole Right entitles a holder to purchase 0.071193 of a Unit. The subscription price per Unit is $5.481."
        )
        out, _ = apply_rights_reextract(_pred(subscription_price=None, subscription_ratio="pro rata", currency=None), text)
        self.assertEqual(out["fields"]["subscription_price"], "5.481")
        self.assertEqual(out["fields"]["subscription_ratio"], "1 right per 1 share or participating warrant; 1 right = 0.071193 unit")
        self.assertEqual(out["fields"]["currency"], "USD")

    def test_fractional_right_and_each_right_share_count(self):
        frac_text = (
            "Shareholders will be issued, at no charge, twenty-five hundredths (or 0.25) of a non-transferable "
            "subscription right for each common share owned on the Record Date. Each whole subscription right will "
            "entitle the holder thereof to purchase one common share at a subscription price of US$0.24 per share."
        )
        out, _ = apply_rights_reextract(_pred(subscription_price="$0.24", subscription_ratio="pro rata", currency="USD"), frac_text)
        self.assertEqual(out["fields"]["subscription_ratio"], "0.25 right per 1 share; 1 whole right = 1 share")
        ep_text = (
            "Record Date Stockholders will receive one Subscription Right for each share of Common Stock. Each "
            "subscription right will entitle the holder to purchase 0.063 shares of common stock at the subscription "
            "price of $5.05 per share."
        )
        out, _ = apply_rights_reextract(_pred(subscription_price="$5.05", subscription_ratio="1 right per 1 common share", currency="USD"), ep_text)
        self.assertEqual(out["fields"]["subscription_ratio"], "1 right per 1 share; 0.063 shares per right")

    def test_pro_rata_grant_keeps_concrete_ratio(self):
        text = (
            "The Company will distribute to all holders of record, at no cost and on a pro rata basis, "
            "transferable subscription rights to purchase shares. Each holder will receive one subscription "
            "right for each share owned. Each right entitles the holder to purchase 3.885 shares."
        )
        out, _ = apply_rights_reextract(_pred(subscription_ratio=None), text)
        self.assertEqual(
            out["fields"]["subscription_ratio"],
            "pro rata; 1 right per 1 share; 3.885 shares per right",
        )
        # Pro-rata language about over-subscription allocation alone must not
        # relabel a concrete entitlement as a pro-rata grant.
        other = (
            "Each holder will receive one subscription right for each share owned. "
            "Unsubscribed shares will be allocated pro rata among holders exercising an over-subscription right."
        )
        out, _ = apply_rights_reextract(_pred(subscription_ratio=None), other)
        self.assertNotIn("pro rata;", out["fields"]["subscription_ratio"])

    def test_formula_prices(self):
        vwap = (
            "The Class B Common Stock will be priced at the lower of (i) 20% discount to the 30-day volume-weighted "
            "average price (\"VWAP\") per share and (ii) 20% discount to the 10-day VWAP per share."
        )
        out, _ = apply_rights_reextract(_pred(subscription_price="$0.08", subscription_ratio="pro rata", currency="USD"), vwap)
        self.assertEqual(out["fields"]["subscription_price"], "20% discount to 30-day or 10-day VWAP")
        unit = (
            "The subscription price per Unit shall be equal to the lesser of (i) $10.00 per Unit or (ii) the volume "
            "weighted average price of the Company's Common Stock over the 10 trading days prior to expiration. "
            "The rights offering of up to $60 million worth of units will be available to holders."
        )
        out, _ = apply_rights_reextract(_pred(subscription_price="$2.05", subscription_ratio="pro rata", currency="USD"), unit)
        self.assertEqual(out["fields"]["subscription_price"], "lesser of $10.00/unit or 10-day VWAP")
        self.assertEqual(out["fields"]["subscription_ratio"], "up to $60 million of units")

    def test_idempotent_and_non_rights_unchanged(self):
        text = "one transferable subscription right to purchase shares at a price to be determined"
        out1, ch1 = apply_rights_reextract(_pred(subscription_ratio=None), text)
        out2, ch2 = apply_rights_reextract(out1, text)
        self.assertEqual(ch2, [])
        self.assertEqual(out2, out1)
        other = {"action_type": "MERGER_AND_ACQUISITION", "fields": {}, "field_status": {}, "field_basis": {}, "quotes": {}}
        self.assertEqual(apply_rights_reextract(other, text), (other, []))


if __name__ == "__main__":
    unittest.main()
