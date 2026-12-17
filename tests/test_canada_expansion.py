import json
import unittest
from pathlib import Path

from tools.canada_dividend_evidence import (
    _lead_regex_extract, declared_date_in_sentence, infer_currency, parse_dividend,
)

ROOT = Path(__file__).resolve().parents[1]


class CanadaExpansionParsingTests(unittest.TestCase):
    def test_cents_per_share_imo(self):
        txt = ("Calgary, AB – October 30, 2026 – Imperial Oil Limited today declared a quarterly dividend of 87 cents per share "
               "on the outstanding common shares of the company, payable on January 1, 2027, to shareholders of record at the "
               "close of business on December 3, 2026.")
        got = parse_dividend(txt, {"dividendAmount": "0.87", "dividendPayDate": "2027-01-01"})
        self.assertEqual((got["amount"], got["record"], got["pay"]), (0.87, "2026-12-03", "2027-01-01"))

    def test_distributed_on_or_about_wpm(self):
        txt = ("Wheaton Precious Metals Corp. announced that its Board of Directors has declared its fourth quarterly cash "
               "dividend payment for 2026 of US$0.195 per common share. The fourth quarterly cash dividend for 2026 will be paid "
               "to holders of record of Wheaton common shares as of the close of business on November 19, 2026, and will be "
               "distributed on or about December 3, 2026.")
        got = parse_dividend(txt, {"dividendAmount": "0.195", "dividendPayDate": "2026-12-03"})
        self.assertEqual((got["amount"], got["record"], got["pay"]), (0.195, "2026-11-19", "2026-12-03"))

    def test_declared_date_avoids_payable_and_quarter_end(self):
        self.assertEqual(declared_date_in_sentence(
            "We also returned $270 million in dividends this quarter and we declared a $0.50 per share dividend on October 22, 2026."),
            "2026-10-22")
        self.assertIsNone(declared_date_in_sentence(
            "BCE's Board of Directors today declared a quarterly dividend of $0.4375 per common share, payable on January 15, 2027 "
            "to shareholders of record at the close of business on December 15, 2026."))
        self.assertIsNone(declared_date_in_sentence(
            "On November 3, 2026, the Company's Board of Directors declared a quarterly dividend of $0.22 per common share, "
            "payable on December 31, 2026 to shareholders of record on December 15, 2026."))

    def test_currency_inference(self):
        self.assertEqual(infer_currency("All amounts expressed in U.S. dollars TORONTO, November 9, 2026", ""), "USD")
        self.assertEqual(infer_currency("dividend of US$0.55 per share", "declared a quarterly dividend of US$0.55 per share"), "USD")
        self.assertEqual(infer_currency("dividend increases to $0.385 U.S. per common share", "dividend increases to $0.385 U.S. per common share"), "USD")
        self.assertEqual(infer_currency("dividend of $1.00 per share", "payable in Canadian dollars, $1.00 per share"), "CAD")

    def test_structured_official_ir_lead_regex(self):
        gf = "Common share information 2026 Declared date Record date Payment date Quarterly dividend ($) Nov 4 Dec 3 Dec 31 0.6700 July 28"
        bn = "Declaration Distribution Period Record Date Payment Date Distribution/Share USD Distribution/Share CAD Nov 12, 2026 Oct - Dec 2026 Dec 16, 2026 Dec 31, 2026 $0.07 USD Aug 12, 2026"
        tou = "Base Dividend December 1, 2026 Declaration date December 15, 2026 Record date December 31, 2026 Payment date $0.525 Amount (C$ per common share)"
        leads = json.loads((ROOT / "data/canada-ir-leads.json").read_text())
        g = _lead_regex_extract(gf, leads["GWO"])
        b = _lead_regex_extract(bn, leads["BN"])
        t = _lead_regex_extract(tou, leads["TOU"])
        self.assertEqual((g["announcement"], g["record"], g["pay"], g["amount"], g["currency"]), ("2026-11-04", "2026-12-03", "2026-12-31", 0.67, "CAD"))
        self.assertEqual((b["announcement"], b["record"], b["pay"], b["amount"], b["currency"]), ("2026-11-12", "2026-12-16", "2026-12-31", 0.07, "USD"))
        self.assertEqual((t["announcement"], t["record"], t["pay"], t["amount"], t["currency"]), ("2026-12-01", "2026-12-15", "2026-12-31", 0.525, "CAD"))

    def test_expanded_gt_integrity_and_currency_audit(self):
        gt = json.loads((ROOT / "data/canada-expanded-gt.json").read_text())
        ev = [json.loads(l) for l in (ROOT / "data/canada-expanded-evidence.jsonl").read_text().splitlines() if l.strip()]
        self.assertEqual(len(gt), 18)
        self.assertEqual(len(ev), 20)
        self.assertEqual({r["ticker"] for r in ev if r["status"] == "blocked"}, {"IFC", "L"})
        usd = sorted(t for t, v in gt.items() if v["currency"] == "USD")
        self.assertEqual(len(usd), 11)
        self.assertEqual(gt["RCI.B"]["announcement_date"], "2026-10-22")
        main_gt = json.loads((ROOT / "data/canada-gt-draft.json").read_text())
        self.assertEqual(len(main_gt), 19)
        self.assertEqual(main_gt["WCN"]["currency"], "USD")
        self.assertEqual(sum(1 for v in main_gt.values() if v["currency"] == "USD"), 1)


if __name__ == "__main__":
    unittest.main()
