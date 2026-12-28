import json
import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path

from d2d.contract import derive_ex_date
from tools.run_incident_tasks import (
    _case_currency_hint, _currency_hint_detail, _normalize_candidate_fields, _same, evaluate, load_incidents,
)

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data/ground-truth.sqlite"
CORE = {"announcement_date", "amount_per_share", "record_date", "payment_date", "ex_date", "currency"}
OPTIONAL = {"board_approval_date", "amount_basis", "pre_split_amount_per_share",
            "declaration_total_per_share", "installment_count", "installment_number"}


class USDividendCore6GTTests(unittest.TestCase):
    def setUp(self):
        self.inc = load_incidents(DB, date(2025, 12, 1), date(2026, 12, 7))
        self.by = {(i["ticker"], i["announcement_date"]): i for i in self.inc}

    def test_40_events_all_have_six_core_fields(self):
        self.assertEqual(len(self.inc), 40)
        for i in self.inc:
            self.assertEqual(set(i["core"]), CORE, i["ticker"])
            self.assertIn(i["core"]["currency"], {"USD"})
            rd = date.fromisoformat(i["core"]["record_date"])
            self.assertEqual(i["core"]["ex_date"], derive_ex_date(rd)[0].isoformat(), i["ticker"])
            self.assertTrue(set(i["optional"]) <= OPTIONAL)
        self.assertEqual(self.by[("JNJ", "2026-10-13")]["core"]["ex_date"], "2026-11-24")
        self.assertEqual(self.by[("URI", "2026-10-21")]["core"]["ex_date"], "2026-11-11")
        self.assertEqual(self.by[("AAPL", "2026-11-02")]["core"]["currency"], "USD")

    def test_optional_fields_preserved(self):
        aph = self.by[("APH", "2026-08-06")]["optional"]
        self.assertEqual(aph, {"board_approval_date": "2026-08-05", "amount_basis": "post_split", "pre_split_amount_per_share": "0.25"})
        dis = [i for i in self.inc if i["ticker"] == "DIS" and i["announcement_date"] == "2026-11-17"]
        self.assertEqual(len(dis), 2)
        self.assertEqual({d["optional"]["installment_number"] for d in dis}, {"1", "2"})
        self.assertTrue(all(d["optional"]["installment_count"] == "2" for d in dis))
        self.assertEqual(self.by[("APH", "2026-10-28")]["optional"], {"board_approval_date": "2026-10-27"})

    def test_backfill_audit(self):
        audit = json.loads((ROOT / "data/us-dividend-core6-backfill.json").read_text())
        self.assertEqual(audit["events"], 40)
        self.assertEqual(len(audit["rows"]), 40)
        for row in audit["rows"]:
            self.assertTrue(row["ex_date"] and row["currency"] == "USD")
            self.assertIn("T+1", row["ex_date_basis"])
        uri = [r for r in audit["rows"] if r["ticker"] == "URI"][0]
        self.assertEqual((uri["old_explicit_ex_date"], uri["ex_date"]), ("2026-11-10", "2026-11-11"))
        self.assertEqual({r["ticker"] for r in audit["rows"] if r["currency_evidence_count"] == 0}, {"BMY", "META"})

    def test_normalize_candidate_fields(self):
        n = _normalize_candidate_fields({"record_date": "2026-11-12"}, [{"field": "distribution_amount", "value": "0.27", "quote": "$0.27 per share"}])
        self.assertEqual(n["ex_date"], "2026-11-12")
        self.assertEqual(n["currency"], "USD")
        # explicit wrong ex_date is preserved (must be scored, not silently corrected)
        n2 = _normalize_candidate_fields({"record_date": "2026-11-11", "ex_date": "2026-11-10"}, [])
        self.assertEqual(n2["ex_date"], "2026-11-10")
        # no evidence -> no currency invention
        self.assertNotIn("currency", _normalize_candidate_fields({"record_date": "2026-11-12"}, []))

    def test_same_currency_case_insensitive_and_aliases(self):
        self.assertTrue(_same("currency", "USD", {"currency": "usd"}))
        self.assertTrue(_same("amount_per_share", "0.27", {"distribution_amount": "0.270"}))
        self.assertTrue(_same("payment_date", "2026-11-16", {"pay_date": "2026-11-16"}))
        self.assertFalse(_same("ex_date", "2026-11-11", {"ex_date": "2026-11-10"}))


class NewRulesRunTests(unittest.TestCase):
    def test_rules_only_core6_run(self):
        final = json.loads((ROOT / "reports/us-dividend-core6-rules-results.json").read_text())
        initial = json.loads((ROOT / "reports/us-dividend-core6-rules-initial-results.json").read_text())
        summary = json.loads((ROOT / "data/us-dividend-core6-rules-summary.json").read_text())
        self.assertEqual(len(final), 40)
        self.assertEqual(len(initial), 40)
        self.assertEqual(sum(1 for x in final if x["success"]), 36)
        self.assertEqual(sum(1 for x in initial if x["success"]), 29)
        self.assertEqual(sum(1 for x in final if x["success"]), summary["new_rules_only_run"]["derived_fields_eval_pass"])
        fails = {(x["ticker"], x["announcement_date"]) for x in final if not x["success"]}
        self.assertEqual(fails, {("DOV", "2026-11-06"), ("LOW", "2026-08-28"), ("MAR", "2026-11-05"), ("MCD", "2026-09-17")})
        recovered = {(b["ticker"], b["announcement_date"]) for a, b in zip(initial, final) if not a["success"] and b["success"]}
        self.assertEqual(recovered, {("BMY", "2026-09-16"), ("DIS", "2026-11-17"), ("GOOGL", "2026-10-28"),
                                     ("JNJ", "2026-10-13"), ("META", "2026-09-10"), ("VTR", "2026-09-14")})
        # every passing result has a matching variant carrying ex_date + currency
        for x in final:
            if x["success"]:
                self.assertTrue(any(g.get("ex_date") and g.get("currency") for g in x["got"]), x["ticker"])
        opt_missing = {(x["ticker"], x["announcement_date"], tuple(x["optional_missing"])) for x in final if x["optional_missing"]}
        self.assertEqual(opt_missing, {("APH", "2026-10-28", ("board_approval_date",)), ("DIS", "2026-11-17", ("installment_number",))})

    def test_case_currency_hint_amount_context_beats_noise(self):
        d = tempfile.mkdtemp()
        snap = Path(d) / "snapshots" / "ab"
        snap.mkdir(parents=True)
        (snap / "doc.body").write_text("EUR exposure noted. The Board declared a dividend of $0.63 per share payable on November 2, 2026.", encoding="utf-8")
        self.assertEqual(_case_currency_hint(d, amount="0.63"), "USD")


class CurrencyRigorTests(unittest.TestCase):
    def test_normalize_basis_explicit_vs_symbol(self):
        n = _normalize_candidate_fields({"record_date": "2026-11-12"},
            [{"field": "currency", "value": "USD", "extractor": "currency_explicit_v1"}])
        self.assertEqual(n["_basis"]["currency"], "explicit")
        self.assertEqual(n["_basis"]["ex_date"], "t_plus_1_derived")
        n2 = _normalize_candidate_fields({"record_date": "2026-11-12", "currency": "USD"},
            [{"field": "currency", "value": "USD", "extractor": "currency_symbol_derived_v1"}])
        self.assertEqual(n2["_basis"]["currency"], "symbol_derived")
        n3 = _normalize_candidate_fields({"record_date": "2026-11-12", "ex_date": "2026-11-12"}, [])
        self.assertEqual(n3["_basis"]["ex_date"], "explicit")

    def test_currency_hint_requires_amount_context(self):
        d = tempfile.mkdtemp()
        snap = Path(d) / "snapshots" / "a"; snap.mkdir(parents=True)
        (snap / "doc.body").write_text("The Board declared a dividend of $0.63 per share, payable Nov 16, 2026.", encoding="utf-8")
        self.assertEqual(_currency_hint_detail(d, amount="0.63"), ("USD", "symbol_derived_amount_context"))
        self.assertIsNone(_currency_hint_detail(d, amount="0.99"))  # no amount-context match; no blind USD
        self.assertEqual(_case_currency_hint(d, amount="0.63"), "USD")
        d2 = tempfile.mkdtemp(); snap2 = Path(d2) / "snapshots" / "a"; snap2.mkdir(parents=True)
        (snap2 / "doc.body").write_text("Dividend of US$0.63 per share payable Nov. 16, 2026.", encoding="utf-8")
        self.assertEqual(_currency_hint_detail(d2, amount="0.63"), ("USD", "explicit_amount_context"))
        d3 = tempfile.mkdtemp(); snap3 = Path(d3) / "snapshots" / "a"; snap3.mkdir(parents=True)
        (snap3 / "doc.body").write_text("EUR exposure noted; the dividend amount is 0.63 per share and the ticker uses $ elsewhere.", encoding="utf-8")
        self.assertIsNone(_currency_hint_detail(d3, amount="0.63"))

    def test_webapp_confidence_caps_derived_fields(self):
        data = json.loads((ROOT / "webapp/data.json").read_text())
        us = [r for r in data["rows"] if r.get("suite") == "legacy" and r["region"] == "US" and r["ca_type"] == "CASH_DIVIDEND"]
        self.assertEqual(len(us), 40)
        passes = [r for r in us if r["gt_match"]]
        self.assertEqual(len(passes), 36)
        five = {(r["ticker"], r["announcement_date"]) for r in passes if r["confidence"] == 5}
        self.assertEqual(five, {("BAC", "2026-10-21"), ("NEE", "2026-10-22")})
        self.assertTrue(all(r["confidence"] == 4 for r in passes if (r["ticker"], r["announcement_date"]) not in five))
        for r in passes:
            self.assertIn(r.get("currency_basis"), {"explicit", "symbol_derived", "evidence_derived", "table_derived"})
            self.assertIn(r.get("ex_date_basis"), {"explicit", "t_plus_1_derived"})
            if r["currency_basis"] != "explicit" or r["ex_date_basis"] != "explicit":
                self.assertLessEqual(r["confidence"], 4, r["ticker"])
        s = data["summary"]
        self.assertEqual(s["explicit_core6_pass"], 2)
        self.assertEqual(s["contract_core6_pass"], 36)
        self.assertEqual(s["currency_basis_counts"], {"explicit": 14, "symbol_derived": 20, "evidence_derived": 6})
        self.assertEqual(s["ex_date_basis_counts"], {"explicit": 5, "t_plus_1_derived": 35})
        self.assertIn("caps confidence at 4", data["confidence_rubric"]["note"])
        self.assertIn("NOT inferred", data["confidence_rubric"]["note"])


class EvaluateCore6Tests(unittest.TestCase):
    def _db(self, suggestions):
        d = tempfile.mkdtemp()
        p = Path(d) / "events.sqlite"
        c = sqlite3.connect(p)
        c.execute("CREATE TABLE discovery_candidate (ticker TEXT, metadata TEXT)")
        c.execute("INSERT INTO discovery_candidate VALUES (?,?)", ("TEST", json.dumps({"field_suggestions": suggestions})))
        c.commit(); c.close()
        return d

    def _incident(self, **over):
        core = {"announcement_date": "2026-11-02", "amount_per_share": "0.27", "record_date": "2026-11-12",
                "payment_date": "2026-11-16", "ex_date": "2026-11-12", "currency": "USD"}
        core.update(over)
        return {"ticker": "TEST", "announcement_date": "2026-11-02", "core": core, "optional": {}}

    def test_derived_ex_and_currency_pass(self):
        sug = [
            {"field": "announcement_date", "value": "2026-11-02", "quote": ""},
            {"field": "distribution_amount", "value": "0.27", "quote": "dividend of $0.27 per share"},
            {"field": "record_date", "value": "2026-11-12", "quote": "record on November 12, 2026"},
            {"field": "pay_date", "value": "2026-11-16", "quote": "payable November 16, 2026"},
        ]
        ok, got, missing, _ = evaluate(self._db(sug), self._incident())
        self.assertTrue(ok, missing)
        self.assertEqual(got[0]["ex_date"], "2026-11-12")
        self.assertEqual(got[0]["currency"], "USD")

    def test_explicit_wrong_ex_date_fails(self):
        sug = [
            {"field": "announcement_date", "value": "2026-11-02", "quote": ""},
            {"field": "distribution_amount", "value": "0.27", "quote": "$0.27 per share"},
            {"field": "record_date", "value": "2026-11-12", "quote": "record November 12, 2026"},
            {"field": "pay_date", "value": "2026-11-16", "quote": "payable November 16, 2026"},
            {"field": "ex_date", "value": "2026-11-11", "quote": "ex-date November 11, 2026"},
        ]
        ok, got, missing, _ = evaluate(self._db(sug), self._incident())
        self.assertFalse(ok)
        self.assertIn("ex_date", missing)

    def test_missing_currency_without_evidence_fails(self):
        sug = [
            {"field": "announcement_date", "value": "2026-11-02", "quote": ""},
            {"field": "distribution_amount", "value": "0.27", "quote": "dividend of 0.27 per share"},
            {"field": "record_date", "value": "2026-11-12", "quote": "record November 12, 2026"},
            {"field": "pay_date", "value": "2026-11-16", "quote": "payable November 16, 2026"},
        ]
        ok, _, missing, _ = evaluate(self._db(sug), self._incident())
        self.assertFalse(ok)
        self.assertIn("currency", missing)

    def test_rescore_old_full40(self):
        rows = json.loads((ROOT / "reports/us-dividend-core6-rescore-old-full40.json").read_text())
        self.assertEqual(len(rows), 40)
        self.assertEqual(sum(1 for r in rows if r["old_core4_pass"]), 36)
        self.assertEqual(sum(1 for r in rows if r["new_core6_pass"]), 33)
        failed = {(r["ticker"], r["announcement_date"]) for r in rows if not r["new_core6_pass"]}
        self.assertEqual(failed, {("BMY", "2026-09-16"), ("META", "2026-09-10"), ("URI", "2026-10-21"),
                                  ("DOV", "2026-11-06"), ("LOW", "2026-08-28"), ("MAR", "2026-11-05"), ("MCD", "2026-09-17")})


if __name__ == "__main__":
    unittest.main()
