import unittest
from tools.run_other_ca import _field_matches
from tools.run_ca_pit import evaluate_pit


class _FakeClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0

    def complete(self, **kwargs):
        self.calls += 1
        return self.responses.pop(0)


class PitFieldRoleTests(unittest.TestCase):
    def test_classifier_does_not_retry_on_429(self):
        from types import SimpleNamespace
        from tools.run_ca_pit import classify_family_llm
        client = _FakeClient([SimpleNamespace(text="", error="HTTPError: HTTP Error 429: model request rejected")])
        got = classify_family_llm(client, "BURL", "2026-11-24", [], "MERGER", {}, {})
        self.assertEqual(client.calls, 1)
        self.assertEqual(got["family"], "")
        self.assertIn("429", got["reason"])

    def test_classifier_retries_transient_error_once(self):
        from types import SimpleNamespace
        from tools.run_ca_pit import classify_family_llm
        ok = SimpleNamespace(text='{"family":"OTHER_CORPORATE_ACTION","confidence":0.9,"reason":"buyback"}', error=None)
        client = _FakeClient([SimpleNamespace(text="", error="timeout"), ok])
        got = classify_family_llm(client, "BURL", "2026-11-24", [], "MERGER", {}, {})
        self.assertEqual(client.calls, 2)
        self.assertEqual(got["family"], "OTHER_CORPORATE_ACTION")

    def test_bilingual_description_match(self):
        self.assertTrue(_field_matches("description", "获授权回购额度 $750,000,000",
                                       "The Board authorized an additional share repurchase of up to $750 million."))
        self.assertTrue(_field_matches("description", "披露回购计划于 2026-01 终止",
                                       "The Share Repurchase Program was terminated in January 2026."))
        self.assertFalse(_field_matches("description", "获授权回购额度 $750,000,000",
                                        "The company declared a quarterly dividend."))

    def test_late_disclosed_cash_excluded_from_pit(self):
        ev = {"id": "amzn-onem-20230222", "family": "MERGER",
              "dates": {"completion_date": "2023-02-22"},
              "terms": {"cash_consideration": "Approximately $3.5 billion, net of cash acquired",
                        "target": "1Life Healthcare, Inc. (One Medical)"}}
        fields = {"target": "One Medical", "cash_consideration": "$3.9 billion"}
        s = evaluate_pit(ev, fields, "MERGER", "2022-07-22", 60, [])
        self.assertTrue(s["pit_pass"])
        self.assertEqual(s["pit_expected"], ["target"])
        self.assertEqual(s["late_disclosed_fields"], ["cash_consideration"])
        self.assertFalse(s["full_pass"])

    def test_nvda_effective_date_alias(self):
        ev = {"id": "nvda-split-20240610", "family": "STOCK_SPLIT",
              "dates": {"announcement_date": "2024-05-22", "effective_date": "2024-06-10", "record_date": "2024-06-06"},
              "terms": {"new_per_old": {"new": 10, "old": 1}}}
        fields = {"new_per_old": "10-for-1", "announcement_date": "2024-05-22", "effective_date": "2024-06-06",
                  "market_effective_date": "2024-06-10", "record_date": "2024-06-06"}
        s = evaluate_pit(ev, fields, "STOCK_SPLIT", "2024-05-22", 60, [])
        self.assertTrue(s["pit_pass"])
        self.assertTrue(s["full_pass"])
        self.assertEqual(s["field_aliases_applied"], {"effective_date": "market_effective_date"})

    def test_ew_overlay_and_merger_fields(self):
        import json
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        ov = json.loads((root / "data/gt-announcement-overlay.json").read_text())
        self.assertEqual(ov["ew-autus-20260206"]["announcement_date"], "2026-05-06")
        ev = {"id": "ew-autus-20260206", "family": "MERGER",
              "dates": {"completion_date": "2026-02-06"},
              "terms": {"cash_consideration": "$35.1 million cash; contingent consideration disclosed",
                        "target": "Autus Valve Technologies, Inc."}}
        fields = {"target": "Autus", "cash_consideration": "$35.1 million", "completion_date": "2026-02-06"}
        s = evaluate_pit(ev, fields, "MERGER", "2026-05-06", 60, [])
        self.assertTrue(s["pit_pass"])
        self.assertTrue(s["full_pass"])

    def test_late_disclosed_azo_target_only(self):
        ev = {"id": "azo-imc-20140927", "family": "MERGER",
              "dates": {"completion_date": "2014-09-27"},
              "terms": {"cash_consideration": "$75.7 million, net of cash",
                        "target": "Interamerican Motor Corporation"}}
        fields = {"target": "Interamerican Motor Corporation"}
        s = evaluate_pit(ev, fields, "MERGER", "2014-09-02", 60, [])
        self.assertTrue(s["pit_pass"])
        self.assertEqual(s["pit_expected"], ["target"])
        self.assertEqual(s["late_disclosed_fields"], ["cash_consideration"])


if __name__ == "__main__":
    unittest.main()
