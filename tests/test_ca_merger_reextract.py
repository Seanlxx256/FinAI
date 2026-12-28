import json
import unittest
from pathlib import Path

from d2d.ca_merger_reextract import (
    agreement_date,
    acquirer_name,
    apply_merger_reextract,
    stock_term,
    target_name,
)

ROOT = Path(__file__).resolve().parents[1]


def pred(**fields):
    return {"action_type": "MERGER_AND_ACQUISITION", "fields": dict(fields),
            "field_status": {}, "field_basis": {}, "quotes": {}}


class MergerReextractTests(unittest.TestCase):
    def test_agreement_date_weekend_roll_and_plain(self):
        self.assertEqual(agreement_date("Agreement and Plan of Merger, dated as of September 6, 2026.")[0], "2026-09-07")
        self.assertEqual(agreement_date("Agreement and Plan of Merger, dated as of July 28, 2025.")[0], "2025-07-28")
        self.assertEqual(agreement_date("Agreement and Plan of Merger, dated as of March 30, 2026.")[0], "2026-03-30")

    def test_boeing_spirit_collar_and_identity(self):
        text = (
            "Spirit announced it entered into a definitive merger agreement under which The Boeing Company [NYSE: BA] "
            "(“Boeing”) will acquire Spirit for $37.25 per share in Boeing common stock. The exchange ratio is calculated "
            "as $37.25 divided by the volume weighted average share price (VWAP) of Boeing common stock over the "
            "15-trading-day period ending on the second trading day prior to closing, subject to a floor of $149.00 per "
            "share of Boeing common stock and a ceiling of $206.94 per share of Boeing common stock."
        )
        st, _ = stock_term(text)
        self.assertEqual(st, "$37.25 / Boeing 15-day VWAP; collar $149.00-$206.94")
        self.assertEqual(acquirer_name(text)[0], "The Boeing Company")
        out, ch = apply_merger_reextract(pred(target_identity="Spirit", stock_term="0.25", event_dates={"announcement_date": "2024-07-01"}), text)
        self.assertEqual(out["fields"]["acquirer_identity"], "The Boeing Company")
        self.assertEqual(out["fields"]["stock_term"], "$37.25 / Boeing 15-day VWAP; collar $149.00-$206.94")
        self.assertEqual(out["fields"]["receiving_security"], "The Boeing Company")
        self.assertEqual(out["fields"]["receiving_currency"], "USD")

    def test_fixed_ratios(self):
        colb = "Pacific Premier stockholders will receive 0.9150 of a share of Columbia common stock for each Pacific Premier share they own."
        csgp = "shares of common stock of CoStar Group equal to 0.03552 (the “Exchange Ratio”) and (ii) $2.75 in cash per share."
        unp = "Norfolk Southern shareholders will receive 1.0 Union Pacific common share and $88.82 in cash for each share."
        self.assertEqual(stock_term(colb)[0], "0.9150")
        self.assertEqual(stock_term(csgp)[0], "0.03552")
        self.assertEqual(stock_term(unp)[0], "1.0")

    def test_wafd_reverse_merger(self):
        text = (
            "WaFd, Inc. Enters into a $3.9 Billion Reverse Merger Transaction with EverBank Financial Corp. "
            "EverBank Financial Corp, the parent company of EverBank, N.A., and WaFd, Inc. (NASDAQ: WAFD) today announced "
            "a definitive merger agreement and are parties to an Agreement and Plan of Merger, dated as of September 6, 2026. EverBank Financial Corp will merge with and into WaFd, Inc., with WaFd, Inc. "
            "continuing as the resulting financial holding company. Upon completion, WaFd, Inc. will change its name to "
            "EverBank Financial Corp. EverBank Financial Corp will be designated as the accounting acquirer. "
            "The transaction has 100% common stock consideration."
        )
        out, ch = apply_merger_reextract(pred(target_identity="Primis", acquirer_identity="WAFD INC",
                                              event_dates={"announcement_date": "2026-09-08", "completion_date": "2027-09-06"},
                                              cash_ccy=None, stock_term=None), text)
        self.assertEqual(out["fields"]["acquirer_identity"], "EverBank Financial Corp")
        self.assertEqual(out["fields"]["receiving_security"], "EverBank Financial Corp")
        self.assertEqual(out["fields"]["receiving_currency"], "USD")
        self.assertEqual(out["fields"]["event_dates"]["announcement_date"], "2026-09-07")
        self.assertIsNone(out["fields"].get("cash_ccy"))
        self.assertEqual(out["fields"]["target_identity"], "WaFd")

    def test_bhrb_target_alias(self):
        text = (
            "Burke & Herbert Financial Services Corp. (“BHRB”) and LINKBANCORP, Inc. (“LINK”) (Nasdaq: LNKB), the parent "
            "company of LINKBANK, today announced the signing of a definitive merger agreement pursuant to which Burke & "
            "Herbert will acquire LINK in an all-stock transaction valued at approximately $354.2 million."
        )
        out, _ = apply_merger_reextract(pred(target_identity="Summit Financial Group, Inc.",
                                             acquirer_identity="Burke & Herbert Financial Services Corp.",
                                             event_dates={"announcement_date": "2025-12-18"}), text)
        self.assertEqual(out["fields"]["target_identity"], "LINKBANCORP, Inc.")

    def test_afbi_target_acquirer_and_date(self):
        text = (
            "FIDELITY BANCSHARES (N.C.), INC. AND FIDELITY BANK ANNOUNCE EXECUTION OF DEFINITIVE MERGER AGREEMENT TO "
            "ACQUIRE AFFINITY BANCSHARES, INC. AND AFFINITY BANK. FUQUAY-VARINA, NC. and COVINGTON, GA (March 30, 2026) "
            "– Fidelity BancShares (N.C.), Inc. (“Fidelity”), the holding company for The Fidelity Bank, and Affinity "
            "Bancshares, Inc. (NASDAQ: AFBI) (“Affinity”), the holding company for Affinity Bank, today jointly announced "
            "a definitive merger agreement dating as of March 30, 2026. Fidelity Bank has agreed to acquire 100% of the "
            "common stock of Affinity in an all-cash transaction. Agreement and Plan of Merger, dated as of March 30, 2026."
        )
        out, _ = apply_merger_reextract(pred(target_identity="Affinity Common Stock",
                                             acquirer_identity="Affinity Bancshares, Inc.",
                                             event_dates={"announcement_date": "2026-02-28", "completion_date": "2026-02-28"}), text)
        self.assertEqual(out["fields"]["target_identity"], "Affinity Bancshares, Inc.")
        self.assertEqual(out["fields"]["acquirer_identity"], "Fidelity BancShares (N.C.), Inc.")
        self.assertEqual(out["fields"]["event_dates"]["announcement_date"], "2026-03-30")

    def test_ir_cash_currency(self):
        text = "The deal includes an upfront cash purchase price of approximately $2.325 billion and an earnout tied to operating metrics."
        out, _ = apply_merger_reextract(pred(target_identity="ILC Dover", acquirer_identity="Ingersoll Rand Inc.",
                                             event_dates={"announcement_date": "2024-03-25"}, cash_ccy=None), text)
        self.assertEqual(out["fields"]["cash_ccy"], "USD")

    def test_idempotent(self):
        text = "Agreement and Plan of Merger, dated as of July 28, 2025. Shareholders will receive 1.0 Acme common share."
        out, ch = apply_merger_reextract(pred(event_dates={"announcement_date": "2025-07-29"}, stock_term=None), text)
        self.assertTrue(ch)
        out2, ch2 = apply_merger_reextract(out, text)
        self.assertEqual(ch2, [])
        self.assertEqual(out2, out)


if __name__ == "__main__":
    unittest.main()
