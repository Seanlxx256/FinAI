import json
import unittest
from pathlib import Path

from tools.english_market_evidence import (
    add_business_days, parse_asx_dividends_text, parse_date, parse_hkex_form,
)
from tools.market_registry import validate_gt_event_v2
from tools.run_english_dividends import score_fields

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures/english"


class EnglishParsingTests(unittest.TestCase):
    def test_parse_dates_au_hk_formats(self):
        cases = {
            "27 October 2026": "2026-10-27", "05 November 2026": "2026-11-05", "20 Aug 26": "2026-08-20",
            "29 Sep 26": "2026-09-29", "20/8/2026": "2026-08-20", "21/9/2026": "2026-09-21",
            "2026-08-18": "2026-08-18", "27 October 2026 12:00": "2026-10-27", "18/08/2026": "2026-08-18",
        }
        for raw, want in cases.items():
            self.assertEqual(parse_date(raw), want, raw)
        self.assertEqual(add_business_days("2026-09-04", -1), "2026-09-03")
        self.assertEqual(add_business_days("2026-08-31", -1), "2026-08-28")

    def test_asx_dividends_table_parsing(self):
        bhp = parse_asx_dividends_text((FIX / "asx_bhp.txt").read_text(), "BHP")
        self.assertEqual(len(bhp), 3)
        final = [r for r in bhp if r["ex_date"] == "2026-09-03"][0]
        self.assertEqual((final["amount_per_share"], final["currency"], final["record_date"], final["payment_date"], final["period_type"]),
                         (0.99, "USD", "2026-09-04", "2026-09-23", "final"))
        self.assertIn("USD 0.99", final["further"])
        self.assertEqual(final["div_amount_raw"], "99c")  # trap: 99c is USD declared, not AUD
        cba = parse_asx_dividends_text((FIX / "asx_cba.txt").read_text(), "CBA")
        self.assertEqual([(r["amount_per_share"], r["ex_date"]) for r in cba][-1], (2.7, "2026-08-19"))
        wbc = parse_asx_dividends_text((FIX / "asx_wbc.txt").read_text(), "WBC")
        self.assertEqual([(r["amount_per_share"], r["ex_date"], r["record_date"], r["payment_date"]) for r in wbc][-1],
                         (0.77, "2026-11-05", "2026-11-06", "2026-12-21"))

    def test_hkex_form_parser_hsbc(self):
        p = parse_hkex_form((FIX / "hkex_hsbc.txt").read_text(), as_of="2026-12-16")
        self.assertEqual((p["announcement_date"], p["amount_per_share"], p["currency"], p["ex_date"], p["record_date"], p["payment_date"]),
                         ("2026-10-27", 0.10, "USD", "2026-11-05", "2026-11-06", "2026-12-17"))
        self.assertEqual((p["period_type"], p["frequency"], p["approval_required"], p["announcement_status"], p["event_status"]),
                         ("interim", "quarterly", False, "approved", "approved"))
        self.assertFalse(p["ex_record_exception"])
        self.assertEqual(p["book_close_period"], "Not applicable")

    def test_hkex_form_parser_book_close_china_mobile(self):
        p = parse_hkex_form((FIX / "hkex_cm.txt").read_text(), as_of="2026-12-16")
        self.assertEqual((p["announcement_date"], p["amount_per_share"], p["currency"], p["ex_date"], p["record_date"], p["payment_date"]),
                         ("2026-08-13", 2.51, "CNY", "2026-08-25", "2026-08-31", "2026-09-30"))
        self.assertEqual((p["period_type"], p["frequency"], p["approval_required"], p["event_status"]), ("interim", "semi_annual", False, "paid"))
        self.assertEqual(p["alternate_currency_amounts"], {"HKD": 2.9003})
        self.assertTrue(p["ex_record_exception"])  # 4 business days before record due to book close
        self.assertIn("27 August 2026", p["book_close_period"])

    def test_hkex_form_parser_agm_lifecycle_shk(self):
        p = parse_hkex_form((FIX / "hkex_shk.txt").read_text(), as_of="2026-12-16")
        self.assertEqual((p["announcement_date"], p["amount_per_share"], p["currency"], p["ex_date"], p["record_date"], p["payment_date"]),
                         ("2026-09-10", 2.93, "HKD", "2026-11-10", "2026-11-12", "2026-11-19"))
        self.assertEqual((p["period_type"], p["frequency"]), ("final", "semi_annual"))
        self.assertTrue(p["approval_required"])
        self.assertEqual(p["approval_date"], "2026-11-05")
        self.assertEqual((p["approval_body"], p["announcement_type"], p["announcement_status"], p["event_status"]),
                         ("agm", "results_proposal", "proposed", "paid"))
        self.assertTrue(p["ex_record_exception"])


class EnglishGTTests(unittest.TestCase):
    def setUp(self):
        self.events = json.loads((ROOT / "data/markets/english-pilot-gt.json").read_text())["events"]
        self.by = {e["ric"]: e for e in self.events}

    def test_six_events_validate_v2(self):
        self.assertEqual(len(self.events), 6)
        self.assertEqual({e["market_id"] for e in self.events}, {"AU", "HK"})
        self.assertEqual(len({e["issuer_event_id"] for e in self.events}), 6)
        for e in self.events:
            errs, warns = validate_gt_event_v2(e)
            self.assertEqual(errs, [], e["event_id"])
            self.assertEqual(warns, [], e["event_id"])
            self.assertTrue(e["evidence_quote"])
            self.assertGreaterEqual(len(e.get("supporting_evidence", [])), 2)
        # lifecycle / exceptions
        self.assertTrue(self.by["0016.HK"]["approval_required"])
        self.assertEqual(self.by["0016.HK"]["approval_date"], "2026-11-05")
        self.assertEqual(self.by["0016.HK"]["announcement_status"], "proposed")
        self.assertFalse(self.by["0005.HK"]["approval_required"])
        self.assertEqual(self.by["0005.HK"]["listing_role"], "dual_primary")
        self.assertEqual(self.by["0005.HK"]["alternate_currency_amounts"], {"HKD": 0.783194, "GBP": 0.076926})
        self.assertTrue(self.by["0941.HK"]["ex_record_exception"])
        self.assertTrue(self.by["0016.HK"]["ex_record_exception"])
        self.assertFalse(self.by["0005.HK"]["ex_record_exception"])
        self.assertEqual(self.by["BHP.AX"]["ex_date"], "2026-09-03")
        self.assertEqual(self.by["BHP.AX"]["currency"], "USD")
        self.assertEqual(self.by["CBA.AX"]["source_tier"], "T1_EXCHANGE_DATA")  # exchange table, not filing
        self.assertEqual(self.by["BHP.AX"]["source_tier"], "T1_SEC")
        self.assertEqual(self.by["CBA.AX"]["currency"], "AUD")
        self.assertEqual(self.by["WBC.AX"]["event_status"], "approved")

    def test_validation_catches_bad_event_and_missing_exception(self):
        bad = dict(self.by["0941.HK"])
        bad["ric"] = "0941.TW"
        bad["ex_record_exception"] = False
        errs, warns = validate_gt_event_v2(bad)
        self.assertTrue(any("belongs to" in x for x in errs))
        self.assertTrue(any("ex/record offset" in x for x in warns))

    def test_quote_check_all_pass(self):
        qc = json.loads((ROOT / "data/markets/english-pilot-quote-check.json").read_text())
        self.assertEqual(qc["failures"], 0)
        self.assertGreaterEqual(qc["refs"], 26)
        self.assertTrue(all(c["ok"] for c in qc["checks"]))

    def test_runner_summaries(self):
        base = ROOT / "reports/english-pilot-2026-12-16"
        full = json.loads((ROOT / "reports/english-pilot-runner-results-summary.json").read_text())
        self.assertEqual((full["n"], full["core_pass"], full["all_pass"], full["v2_pass"]), (6, 6, 6, 6))
        t1d = json.loads((base / "ablation-t1f-plus-t1d-summary.json").read_text())
        self.assertEqual((t1d["core_pass"], t1d["all_pass"], t1d["v2_pass"]), (6, 6, 6))
        t1f = json.loads((base / "ablation-t1f-only-summary.json").read_text())
        self.assertEqual((t1f["core_pass"], t1f["all_pass"], t1f["v2_pass"]), (4, 4, 4))  # CBA/WBC need T1-D or T3
        t1f_t3 = json.loads((base / "ablation-t1f-plus-t3-summary.json").read_text())
        self.assertEqual((t1f_t3["core_pass"], t1f_t3["all_pass"], t1f_t3["v2_pass"]), (6, 6, 6))
        t3 = json.loads((base / "ablation-t3-only-summary.json").read_text())
        self.assertEqual((t3["core_pass"], t3["all_pass"], t3["v2_pass"]), (2, 2, 2))
        self.assertTrue(all("T3_ISSUER_IR_LEAD" in e["tiers_used"] for e in t3["events"] if e["core_pass"]))

    def test_source_health_corrections(self):
        h = json.loads((ROOT / "data/markets/english-pilot-source-health.json").read_text())
        self.assertIn("T1-D", h["tier_taxonomy"])
        self.assertIn("GB", h["robots_blocked_markets_correction"])
        self.assertIn("TLS", h["robots_blocked_markets_correction"]["GB"])
        notes = " ".join(c.get("note", "") for c in h["checks"])
        self.assertIn("terms", notes.lower())
        self.assertIn("book close", notes.lower())


class ScoreFieldsTests(unittest.TestCase):
    def test_score_fields_core_all_v2(self):
        expected = {"announcement_date": "2026-10-27", "amount_per_share": 0.1, "record_date": "2026-11-06",
                    "payment_date": "2026-12-17", "ex_date": "2026-11-05", "currency": "USD",
                    "period_type": "interim", "frequency": "quarterly", "approval_required": False,
                    "approval_date": None, "event_status": "approved", "announcement_status": "approved"}
        s = score_fields(expected, dict(expected))
        self.assertTrue(s["core_pass"] and s["all_pass"] and s["v2_pass"])
        wrong = dict(expected, amount_per_share=0.2, approval_required=True)
        s2 = score_fields(expected, wrong)
        self.assertFalse(s2["core_pass"])
        self.assertIn("amount_per_share", s2["missing"])
        self.assertIn("approval_required", s2["missing_v2"])


if __name__ == "__main__":
    unittest.main()
