import unittest

from d2d.ai.task_profiles import fields_for, label_for, normalize, prompt_for


class TaskProfileTests(unittest.TestCase):
    def test_dividend_keeps_the_existing_five_fields(self):
        self.assertEqual(fields_for("dividend"),
                         ["ticker", "announcement_date", "amount_per_share",
                          "record_date", "payment_date"])

    def test_each_family_declares_its_own_fields(self):
        self.assertIn("new_per_old", fields_for("split"))
        self.assertIn("cash_consideration", fields_for("merger"))
        self.assertIn("child_ticker", fields_for("spin_off"))
        self.assertIn("event_stage", fields_for("buyback"))

    def test_aliases_and_unknown_profiles(self):
        self.assertEqual(normalize("CASH_DIVIDEND"), "dividend")
        self.assertEqual(normalize("stock_split"), "split")
        self.assertEqual(normalize("buyback"), "buyback")
        self.assertEqual(label_for("buyback"), "share buyback / tender offer")
        self.assertEqual(normalize("rights_issue"), "rights_issue")
        self.assertEqual(normalize("special_cash_dividend"), "special_dividend")
        with self.assertRaises(ValueError):
            normalize("not_a_real_ca_profile")
        self.assertEqual(label_for("merger"), "merger / acquisition")

    def test_family_prompts_gate_on_primary_sources(self):
        for profile in ("split", "merger", "spin_off"):
            prompt = prompt_for(profile)
            self.assertIn("PRIMARY SOURCES ONLY", prompt)
            self.assertIn('"pick"', prompt)
        self.assertEqual(prompt_for("dividend"), "")
