import unittest

from d2d.ca_benchmark import field_matches
from d2d.ca_prediction_repair import repair_prediction_evidence


def _pred(**kw):
    return {
        "action_type": "MERGER_AND_ACQUISITION",
        "fields": {"currency": "USD", "consideration_type": "stock", **kw.pop("fields", {})},
        "field_status": {"currency": "PRESENT", **kw.pop("status", {})},
        "field_basis": {"currency": "explicit", **kw.pop("basis", {})},
        "quotes": kw.pop("quotes", {}),
    }


class PredictionRepairTests(unittest.TestCase):
    def test_cash_term_from_explicit_quote_and_cash_currency(self):
        pred = _pred(
            fields={"cash_term": None, "cash_ccy": None, "stock_term": "1.5900", "consideration_type": "stock"},
            status={"cash_term": "NOT_APPLICABLE", "cash_ccy": "NOT_APPLICABLE"},
            quotes={"cash_term": "$17.51", "stock_term": "1.5900"},
        )
        out = repair_prediction_evidence(pred)
        self.assertEqual(out["fields"]["cash_term"], "17.51")
        self.assertEqual(out["fields"]["cash_ccy"], "USD")
        self.assertEqual(out["field_status"]["cash_term"], "PRESENT")
        self.assertEqual(out["field_basis"]["cash_term"], "explicit")
        self.assertEqual(out["field_basis"]["cash_ccy"], "explicit")
        self.assertEqual(repair_prediction_evidence(out), out)  # idempotent

    def test_option_election_from_truncated_either_or_quote(self):
        quote = "each outstanding share ... either (i) 0.45925 shares of Third Coast common stock or (ii) an amount of cas"
        pred = _pred(
            fields={"option_election": None, "cash_ccy": None, "stock_term": "0.45925", "consideration_type": "mixed"},
            status={"option_election": "NOT_DISCLOSED_AT_ANNOUNCEMENT", "cash_ccy": "NOT_APPLICABLE"},
            quotes={"stock_term": quote},
        )
        out = repair_prediction_evidence(pred)
        self.assertEqual(out["fields"]["option_election"], {"election_type": "stock_or_cash"})
        self.assertEqual(out["fields"]["cash_ccy"], "USD")
        self.assertEqual(out["field_status"]["option_election"], "PRESENT")
        self.assertEqual(out["field_basis"]["option_election"], "explicit")

    def test_mixed_deal_gets_cash_currency_only(self):
        pred = _pred(
            fields={"cash_ccy": None, "stock_term": "2.1794", "consideration_type": "mixed"},
            status={"cash_ccy": "NOT_APPLICABLE"},
            quotes={"stock_term": "2.1794"},
        )
        out = repair_prediction_evidence(pred)
        self.assertEqual(out["fields"].get("cash_ccy"), "USD")
        self.assertNotIn("option_election", {k for k, v in out["fields"].items() if v})
        self.assertIsNone(out["fields"].get("cash_term"))

    def test_stock_only_deal_unchanged(self):
        pred = _pred(
            fields={"cash_term": None, "cash_ccy": None, "stock_term": "0.6500", "consideration_type": "stock"},
            status={"cash_term": "NOT_APPLICABLE", "cash_ccy": "NOT_APPLICABLE"},
            quotes={"stock_term": "0.6500"},
        )
        out = repair_prediction_evidence(pred)
        self.assertEqual(out["fields"], pred["fields"])
        self.assertEqual(out["field_status"], pred["field_status"])

    def test_non_merger_prediction_unchanged(self):
        pred = {"action_type": "RIGHTS_ISSUE", "fields": {"currency": None}, "field_status": {}, "quotes": {"subscription_price": "$0.08"}}
        self.assertEqual(repair_prediction_evidence(pred), pred)


class RatioNormalizationTests(unittest.TestCase):
    def test_share_ratio_qualifier_equivalence(self):
        self.assertTrue(field_matches("split_ratio", "0.0056 shares per share",
                                      "0.0056 shares of common stock per share of common stock"))

    def test_explicit_approx_percentage_equivalence(self):
        self.assertTrue(field_matches("split_ratio", "variable (price-based; approx. 9%)", "9%"))
        self.assertFalse(field_matches("split_ratio", "variable (price-based; approx. 9%)", "10%"))

    def test_non_equivalent_ratios_still_fail(self):
        self.assertFalse(field_matches("split_ratio", "1 preferred share per 1 common share", "25%"))
        self.assertFalse(field_matches("subscription_ratio", "pro rata", "1 right per 1 common share"))


if __name__ == "__main__":
    unittest.main()
