import json
import unittest
from pathlib import Path

from d2d.ca_followup_reextract import (
    apply_lark_stock_dividend_exdate,
    apply_special_cash_exdate,
    build_sitc_spinoff_prediction,
    extract_co_declared_cash_payable_date,
    extract_ex_dividend_date,
)

ROOT = Path(__file__).resolve().parents[1]
EV = {r["ticker"]: r for r in json.loads((ROOT / "data/ca11-followup-evidence-2026-12-18.json").read_text(encoding="utf-8"))["records"]}


def pred(action, **fields):
    return {"action_type": action, "fields": dict(fields), "field_status": {}, "field_basis": {}, "quotes": {}, "sources": []}


class FollowupReextractTests(unittest.TestCase):
    def test_special_cash_exchange_set_exdates(self):
        self.assertEqual(extract_ex_dividend_date(EV["BGSF"]["text"])[0], "2025-10-01")
        self.assertEqual(extract_ex_dividend_date(EV["FF"]["text"])[0], "2024-04-10")
        self.assertEqual(extract_ex_dividend_date(EV["ABIO"]["text"])[0], "2024-08-29")
        for tk, d in (("BGSF", "2025-10-01"), ("FF", "2024-04-10"), ("ABIO", "2024-08-29")):
            out, ch = apply_special_cash_exdate(pred("SPECIAL_CASH_DIVIDEND", amount_per_share="1", ex_date=None), EV[tk]["text"])
            self.assertEqual(out["fields"]["ex_date"], d)
            self.assertEqual(out["field_status"]["ex_date"], "PRESENT")
            self.assertIn("ex_date", ch)
            out2, ch2 = apply_special_cash_exdate(out, EV[tk]["text"])
            self.assertEqual(ch2, [])

    def test_special_cash_trade_ex_dividend_on(self):
        text = ("FIZZ will trade ex-dividend on June 24, 2024, and the payment date for this dividend "
                "will be on or before July 24, 2024.")
        self.assertEqual(extract_ex_dividend_date(text)[0], "2024-06-24")
        out, ch = apply_special_cash_exdate(pred("SPECIAL_CASH_DIVIDEND", amount_per_share="3.25", ex_date=None), text)
        self.assertEqual(out["fields"]["ex_date"], "2024-06-24")
        self.assertIn("ex_date", ch)

    def test_lark_co_declared_cash_payable_date(self):
        d, q = extract_co_declared_cash_payable_date(EV["LARK"]["text"])
        self.assertEqual(d, "2026-11-27")
        self.assertIn("November 27, 2026", q)
        out, ch = apply_lark_stock_dividend_exdate(pred("STOCK_OR_BONUS_DIVIDEND", split_ratio="5%", split_direction="bonus", ex_date="2026-12-16"), EV["LARK"]["text"])
        self.assertEqual(out["fields"]["ex_date"], "2026-11-27")
        self.assertEqual(out["field_basis"]["ex_date"], "co_declared_cash_payable_date")
        self.assertIn("ex_date", ch)

    def test_sitc_spinoff_prediction(self):
        split = pred("STOCK_SPLIT_REVERSE", issuer_identity={"ticker": "SITC", "cik": "0000894315", "name": "SITE Centers Corp."})
        split["sources"] = [{"url": "https://www.sec.gov/Archives/edgar/data/894315/000095017024087497/sitc-ex99_1.htm"}]
        out = build_sitc_spinoff_prediction(split, EV["SITC"]["text"])
        self.assertIsNotNone(out)
        self.assertEqual(out["action_type"], "DEMERGER_OR_SPIN_OFF")
        self.assertEqual(out["fields"]["child_ticker"], "CURB")
        self.assertEqual(out["fields"]["parent_identity"]["ticker"], "SITC")
        self.assertNotIn("stock_rate", out["fields"])
        self.assertEqual(out["field_status"]["stock_rate"], "NOT_DISCLOSED_AT_ANNOUNCEMENT")
        self.assertEqual(out["field_status"]["child_ticker"], "PRESENT")
        self.assertIsNone(out["fields"].get("ex_date"))


if __name__ == "__main__":
    unittest.main()
