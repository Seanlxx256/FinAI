import unittest

from d2d.ca_followup_reextract import build_coannounced_spinoff_prediction
from d2d.ca_prediction_repair import repair_prediction_evidence
from d2d.ca_runtime_reextract import _repair_buyback_execution
from d2d.ca_source_reextract import apply_source_reextract, extract_spinoff


class CFixRecoveryTests(unittest.TestCase):
    def test_spinoff_prefers_explicit_ex_distribution_market_start(self):
        text = (
            "Beginning on June 15, 2026 and continuing through June 26, 2026, it is expected "
            "that there will be two markets in Honeywell common stock on Nasdaq: a regular-way "
            "market under HON and an \u201cex distribution\u201d market under HONIV. "
            "Honeywell shareholders will receive one share of Honeywell Aerospace common stock "
            "for every two shares of Honeywell common stock."
        )
        fields, _quotes, _basis, _statuses = extract_spinoff(text)
        self.assertEqual(fields["ex_date"], "2026-06-15")
        self.assertEqual(fields["stock_rate"], {"child": 1, "parent": 2})

    def test_spinoff_child_issuance_uses_explicit_share_count(self):
        text = (
            "FedEx will distribute approximately 119,273,833 shares of our common stock in the "
            "Spin-Off, giving effect to a distribution ratio of one share of our common stock "
            "for every two shares of FedEx common stock."
        )
        fields, _quotes, _basis, _statuses = extract_spinoff(text)
        self.assertEqual(fields["child_issuance"], "119,273,833")
        self.assertEqual(fields["stock_rate"], {"child": 1, "parent": 2})

    def test_spinoff_replaces_percentage_ratio_but_not_a_correct_explicit_date(self):
        pred = {
            "action_type": "DEMERGER_OR_SPIN_OFF",
            "fields": {
                "stock_rate": "80.1%", "ex_date": "2026-01-04",
                "child_issuance": None,
            },
            "field_status": {
                "stock_rate": "PRESENT", "ex_date": "PRESENT",
                "child_issuance": "NOT_DISCLOSED_AT_ANNOUNCEMENT",
            },
            "quotes": {},
        }
        text = (
            "From May 27, 2026 through May 29, 2026 there will be two markets with an "
            "ex-distribution market. FedEx stockholders receive one share of FedEx Freight "
            "common stock for every two shares of FedEx common stock. FedEx will distribute "
            "approximately 119,273,833 shares of our common stock in the Spin-Off."
        )
        repaired, changed = apply_source_reextract(pred, text)
        self.assertIn("stock_rate", changed)
        self.assertIn("ex_date", changed)
        self.assertIn("child_issuance", changed)
        self.assertEqual(repaired["fields"]["stock_rate"], {"child": 1, "parent": 2})
        self.assertEqual(repaired["fields"]["ex_date"], "2026-05-27")
        self.assertEqual(repaired["fields"]["child_issuance"], "119,273,833")

    def test_coannounced_spinoff_child_ticker(self):
        existing = {
            "action_type": "STOCK_SPLIT_REVERSE",
            "fields": {"issuer_identity": {"ticker": "SITC", "cik": "894315", "name": "SITE Centers Corp."}},
        }
        text = (
            "In October 2023, announced the expected spin-off of the Company's Convenience "
            "assets into a separate publicly-traded REIT to be named Curbline Properties Corp. "
            "(\u201cCurbline Properties\u201d or \u201cCURB\u201d)."
        )
        pred = build_coannounced_spinoff_prediction(existing, text)
        self.assertIsNotNone(pred)
        self.assertEqual(pred["action_type"], "DEMERGER_OR_SPIN_OFF")
        self.assertEqual(pred["fields"]["child_ticker"], "CURB")
        self.assertEqual(pred["field_status"]["ex_date"], "NOT_DISCLOSED_AT_ANNOUNCEMENT")

    def test_buyback_execution_reextract_reads_quarterly_total(self):
        seed = {
            "action_type": "BUYBACK_OR_TENDER",
            "fields": {"event_stage": "execution", "event_date": "2024-07-26"},
            "field_status": {}, "field_basis": {}, "quotes": {}, "sources": [],
        }
        docs = [{
            "url": "https://www.sec.gov/example", "sha256": "a" * 64, "publication_date": "2024-07-26",
            "text": (
                "Total Number of Shares Purchased Average Price Paid per Share "
                "Q2 2024 Total 23,102 $40.01 23,102 503,874"
            ),
        }]
        out = _repair_buyback_execution(seed, docs, [])
        self.assertEqual(out["fields"]["buyback_price"], "$40.01 per share")

    def test_cash_election_currency_from_quoted_cash_branch(self):
        pred = {
            "action_type": "MERGER_AND_ACQUISITION",
            "fields": {
                "consideration_type": "stock", "option_election": {"election_type": "stock_or_cash"},
                "cash_ccy": None, "cash_term": None, "receiving_currency": "USD",
            },
            "field_status": {"cash_ccy": "NOT_APPLICABLE"},
            "field_basis": {},
            "quotes": {"stock_term": "(i) approximately $12.60 in cash and (ii) 0.13540 shares of common stock"},
        }
        out = repair_prediction_evidence(pred)
        self.assertEqual(out["fields"]["cash_ccy"], "USD")
        self.assertEqual(out["field_status"]["cash_ccy"], "PRESENT")


if __name__ == "__main__":
    unittest.main()
