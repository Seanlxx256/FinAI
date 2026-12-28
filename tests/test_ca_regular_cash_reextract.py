import json
import unittest
from pathlib import Path

from d2d.ca_regular_cash_reextract import (
    apply_regular_cash_update,
    build_dis_second_installment,
    build_missed_prediction,
    extract_dis_installments,
    extract_regular_cash_fields,
)

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = {r["ticker"]: r for r in json.loads((ROOT / "data/ca11-regular-cash-evidence-2026-12-18.json").read_text(encoding="utf-8"))["records"]}


class RegularCashReextractTests(unittest.TestCase):
    def test_five_missed_release_amounts_and_record_dates(self):
        expect = {
            "AXP": ("0.95", "2026-10-09", "2026-11-10"),
            "BAC": ("0.32", "2026-12-04", "2026-12-24"),
            "DOV": ("0.525", "2026-11-30", "2026-12-15"),
            "MAR": ("0.73", "2026-11-19", "2026-12-31"),
            "MCD": ("1.93", "2026-12-01", "2026-12-15"),
        }
        for tk, (amt, rec, pay) in expect.items():
            f, q, b, s = extract_regular_cash_fields(EVIDENCE[tk]["text"])
            self.assertEqual(f["amount_per_share"], amt, tk)
            self.assertEqual(f["record_date"], rec, tk)
            self.assertEqual(f["ex_date"], rec, tk)
            self.assertEqual(f["payment_date"], pay, tk)
            self.assertEqual(f["currency"], "USD", tk)
            self.assertEqual(s["ex_date"], "DERIVED")
            self.assertEqual(b["ex_date"], "t_plus_1_derived")

    def test_intc_and_nee_existing_predictions(self):
        f, q, b, s = extract_regular_cash_fields(EVIDENCE["INTC"]["text"])
        self.assertEqual((f["amount_per_share"], f["record_date"], f["ex_date"], f["payment_date"]), ("0.125", "2024-08-07", "2024-08-07", "2024-09-01"))
        f2, _, _, _ = extract_regular_cash_fields(EVIDENCE["NEE"]["text"])
        self.assertEqual((f2["amount_per_share"], f2["record_date"], f2["ex_date"], f2["payment_date"]), ("0.6232", "2026-11-27", "2026-11-27", "2026-12-15"))
        old = {"action_type": "REGULAR_CASH_DIVIDEND", "fields": {"amount_per_share": "0.6232", "currency": "USD", "ex_date": "2026-06-05", "record_date": "2026-06-05", "payment_date": "2026-06-15", "issuer_identity": {"ticker": "NEE"}},
               "field_status": {"ex_date": "DERIVED"}, "field_basis": {"currency": "explicit", "ex_date": "t_plus_1_derived"}, "quotes": {}, "sources": []}
        out, changed = apply_regular_cash_update(old, EVIDENCE["NEE"])
        self.assertEqual(out["fields"]["ex_date"], "2026-11-27")
        self.assertEqual(out["fields"]["record_date"], "2026-11-27")
        self.assertEqual(out["fields"]["payment_date"], "2026-12-15")
        self.assertIn("ex_date", changed)

    def test_dis_two_installments_and_second_prediction(self):
        inst = extract_dis_installments(EVIDENCE["DIS"]["text"])
        self.assertEqual(len(inst), 2)
        self.assertEqual((inst[0]["record_date"], inst[0]["payment_date"]), ("2026-12-16", "2027-01-22"))
        self.assertEqual((inst[1]["record_date"], inst[1]["payment_date"], inst[1]["ex_date"]), ("2027-06-11", "2027-07-13", "2027-06-11"))
        first = {"action_type": "REGULAR_CASH_DIVIDEND", "fields": {"amount_per_share": "1", "currency": "USD", "ex_date": "2026-12-16", "record_date": "2026-12-16", "payment_date": "2027-01-22", "issuer_identity": {"ticker": "DIS"}},
                 "field_status": {"ex_date": "DERIVED"}, "field_basis": {"currency": "explicit", "ex_date": "t_plus_1_derived"}, "quotes": {}, "sources": []}
        second = build_dis_second_installment(first, inst[1], EVIDENCE["DIS"])
        self.assertEqual(second["fields"]["ex_date"], "2027-06-11")
        self.assertEqual(second["fields"]["record_date"], "2027-06-11")
        self.assertEqual(second["fields"]["payment_date"], "2027-07-13")
        self.assertEqual(second["installment"], 2)
        self.assertEqual(first["fields"]["ex_date"], "2026-12-16")

    def test_build_missed_prediction_has_required_fields_and_sources(self):
        pred = build_missed_prediction(EVIDENCE["AXP"])
        f = pred["fields"]
        self.assertEqual(f["amount_per_share"], "0.95")
        self.assertEqual(f["currency"], "USD")
        self.assertEqual(f["ex_date"], "2026-10-09")
        self.assertEqual(f["issuer_identity"]["ticker"], "AXP")
        self.assertEqual(pred["field_status"]["ex_date"], "DERIVED")
        self.assertTrue(any("businesswire" in s["url"] for s in pred["sources"]))
        self.assertTrue(pred["quotes"]["amount_per_share"])

    def test_par_value_and_unrelated_amount_not_used(self):
        text = "The Company declared a quarterly dividend of $0.50 per share, par value $0.01 per share."
        f, _, _, _ = extract_regular_cash_fields(text)
        self.assertEqual(f["amount_per_share"], "0.50")


if __name__ == "__main__":
    unittest.main()
