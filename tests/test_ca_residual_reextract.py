import json
import unittest
from pathlib import Path

from d2d.ca_residual_reextract import (
    apply_buyback_ratio,
    apply_lark_co_declared_exdate,
    build_regular_cash_missed,
    build_special_cash_update,
    build_stock_bonus_update,
)

ROOT = Path(__file__).resolve().parents[1]
RECORDS = {r["ticker"]: r for r in json.loads(
    (ROOT / "data/ca11-229-residual-evidence-2026-12-24.json").read_text(encoding="utf-8"))["records"]}


class ResidualReextractTests(unittest.TestCase):
    def test_bgsf_and_abio_updates_use_explicit_exchange_ex_date(self):
        bgsf = build_special_cash_update(RECORDS["BGSF"])
        self.assertEqual(bgsf["action_type"], "SPECIAL_CASH_DIVIDEND")
        self.assertEqual(bgsf["fields"]["amount_per_share"], "2.00")
        self.assertEqual(bgsf["fields"]["ex_date"], "2025-10-01")
        self.assertEqual(bgsf["field_status"]["ex_date"], "PRESENT")
        abio = build_special_cash_update(RECORDS["ABIO"])
        self.assertEqual(abio["fields"]["amount_per_share"], "1.613")
        self.assertEqual(abio["fields"]["ex_date"], "2024-08-29")
        self.assertEqual(abio["field_status"]["ex_date"], "PRESENT")

    def test_gnty_update_uses_record_date_when_no_explicit_ex_date(self):
        pred = build_special_cash_update(RECORDS["GNTY"])
        self.assertEqual(pred["fields"]["amount_per_share"], "2.30")
        self.assertEqual(pred["fields"]["ex_date"], "2025-09-19")
        self.assertEqual(pred["field_status"]["ex_date"], "DERIVED")
        self.assertEqual(pred["fields"]["issuer_identity"]["ticker"], "GNTY")

    def test_msft_regular_cash_from_indexed_press_release(self):
        pred = build_regular_cash_missed(RECORDS["MSFT"])
        self.assertEqual(pred["action_type"], "REGULAR_CASH_DIVIDEND")
        self.assertEqual(pred["fields"]["amount_per_share"], "0.98")
        self.assertEqual(pred["fields"]["ex_date"], "2027-02-18")
        self.assertEqual(pred["fields"]["payment_date"], "2027-03-11")
        self.assertEqual(pred["field_status"]["currency"], "DERIVED")

    def test_lqr_stock_dividend_update(self):
        pred = build_stock_bonus_update(RECORDS["LQR"])
        self.assertEqual(pred["fields"]["split_ratio"], "50%")
        self.assertEqual(pred["fields"]["split_direction"], "bonus")
        self.assertEqual(pred["fields"]["ex_date"], "2024-03-04")
        self.assertEqual(pred["field_status"]["ex_date"], "PRESENT")

    def test_zyne_percent_to_numeric_ratio(self):
        pred = {"action_type": "BUYBACK_OR_TENDER", "fields": {"buyback_ratio": None},
                "field_status": {}, "field_basis": {}, "quotes": {}, "sources": []}
        updated, changed = apply_buyback_ratio(pred, RECORDS["ZYME"])
        self.assertEqual(changed, ["buyback_ratio"])
        self.assertEqual(updated["fields"]["buyback_ratio"], "0.06")
        self.assertEqual(updated["field_status"]["buyback_ratio"], "PRESENT")

    def test_lark_uses_co_declared_cash_payment_date(self):
        item = {"predictions": [
            {"action_type": "REGULAR_CASH_DIVIDEND", "fields": {"payment_date": "2024-11-27"},
             "quotes": {"payment_date": "paid November 27, 2024"}},
            {"action_type": "STOCK_OR_BONUS_DIVIDEND", "fields": {"ex_date": "2024-12-16"},
             "field_status": {}, "field_basis": {}, "quotes": {}},
        ]}
        item, changed = apply_lark_co_declared_exdate(item)
        self.assertEqual(changed, ["STOCK_OR_BONUS_DIVIDEND"])
        stock = item["predictions"][1]
        self.assertEqual(stock["fields"]["ex_date"], "2024-11-27")
        self.assertEqual(stock["field_basis"]["ex_date"], "co_declared_cash_payable_date")


if __name__ == "__main__":
    unittest.main()
