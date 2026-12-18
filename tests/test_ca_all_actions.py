import unittest

from d2d.ca_action_spec import (
    ACTION_TYPES,
    action_type_for_profile,
    all_specs,
    profile_for,
    required_fields_for,
    required_fields_for_reference,
    spec,
)
from d2d.ai import task_profiles
from d2d.ca_benchmark import build_tasks, evaluate_reference, field_matches, load_references
from d2d.sources.ca_all_extract import detect_actions, extract_for
from d2d.sources.sec_trading_suspensions import parse_entries


class ActionSpecTests(unittest.TestCase):
    def test_eleven_specs_and_profiles(self):
        self.assertEqual(len(ACTION_TYPES), 11)
        self.assertEqual(len(list(all_specs())), 11)
        for action in ACTION_TYPES:
            self.assertTrue(spec(action).profile)
            self.assertIn(spec(action).profile, task_profiles.PROFILES)
        # Return-of-capital references in the current GT are tax-character
        # notices, so they have no price-impact required fields.
        self.assertEqual(required_fields_for("RETURN_OF_CAPITAL"), ())
        self.assertTrue(required_fields_for("REGULAR_CASH_DIVIDEND"))
        self.assertEqual(profile_for("BUYBACK_OR_TENDER"), "buyback")
        self.assertEqual(profile_for("RIGHTS_ISSUE"), "rights_issue")
        self.assertEqual(action_type_for_profile("stock_dividend"), "STOCK_OR_BONUS_DIVIDEND")


class ExtractAllTests(unittest.TestCase):
    def test_split(self):
        fields = extract_for(
            "STOCK_SPLIT_REVERSE",
            "The Board approved a 2-for-1 forward stock split of common stock. "
            "The split is effective February 7, 2025.",
            "TEST", "2025-02-05",
        )
        self.assertEqual(fields["split_ratio"], {"new": 2, "old": 1})
        self.assertEqual(fields["direction"], "forward")
        self.assertEqual(fields["effective_date"], "2025-02-07")

    def test_buyback_amount(self):
        fields = extract_for(
            "BUYBACK_OR_TENDER",
            "The Board authorized a share repurchase program of up to $5.0 billion "
            "with no expiration date.",
            "TEST", "2025-02-05",
        )
        self.assertEqual(fields["event_stage"], "authorization")
        self.assertEqual(fields["authorization_amount"], "5000000000.0")
        self.assertEqual(fields["currency"], "USD")

    def test_regular_dividend(self):
        found = detect_actions(
            "The Board declared a regular quarterly cash dividend of $0.25 per share, "
            "payable on March 1, 2025 to holders of record February 14, 2025.",
            "TEST", "2025-01-15",
        )
        self.assertTrue(any(x["action_type"] == "REGULAR_CASH_DIVIDEND" for x in found))
        fields = next(x for x in found if x["action_type"] == "REGULAR_CASH_DIVIDEND")["fields"]
        self.assertEqual(fields["amount_per_share"], "0.25")
        self.assertEqual(fields["payment_date"], "2025-03-01")

    def test_special_dividend(self):
        found = detect_actions(
            "The Board declared a special cash dividend of $2.00 per share, payable "
            "March 1, 2025 to holders of record February 14, 2025.",
            "TEST", "2025-01-15",
        )
        self.assertTrue(any(x["action_type"] == "SPECIAL_CASH_DIVIDEND" for x in found))

    def test_return_of_capital(self):
        fields = extract_for(
            "RETURN_OF_CAPITAL",
            "The company announced that its 2023 distribution is characterized as a "
            "return of capital for tax purposes.",
            "TEST", "2024-01-15",
        )
        self.assertEqual(fields["distribution_nature"], "return_of_capital_tax_character")
        self.assertEqual(fields["tax_year"], 2023)

    def test_stock_dividend(self):
        found = detect_actions(
            "The Board declared a stock dividend of 50% payable to holders of record "
            "March 1, 2025, distributed March 15, 2025.",
            "TEST", "2025-02-01",
        )
        fields = next(x for x in found if x["action_type"] == "STOCK_OR_BONUS_DIVIDEND")["fields"]
        self.assertEqual(fields["ratio"], "50%")
        self.assertEqual(fields["record_date"], "2025-03-01")

    def test_rights_issue(self):
        fields = extract_for(
            "RIGHTS_ISSUE",
            "The company announced a rights offering. Each holder of record March 1, 2025 "
            "will receive one right for each share held. The subscription price is $5.00 "
            "per share. The subscription period will commence on March 10, 2025 and end on "
            "March 24, 2025. The rights are transferable.",
            "TEST", "2025-02-15",
        )
        self.assertEqual(fields["subscription_ratio"], "1 right per 1 common share")
        self.assertEqual(fields["subscription_price"], "$5.00")
        self.assertTrue(fields["transferable"])

    def test_delisting(self):
        fields = extract_for(
            "DELISTING",
            "The company announced that Nasdaq will delist its common stock because of a "
            "failure to meet the minimum bid price. The last trading date is April 4, 2025 "
            "and delisting will become effective April 8, 2025.",
            "TEST", "2025-03-01",
        )
        self.assertEqual(fields["exchange"], "Nasdaq")
        self.assertEqual(fields["last_trading_date"], "2025-04-04")
        self.assertEqual(fields["effective_date"], "2025-04-08")

    def test_trading_suspension(self):
        fields = extract_for(
            "TRADING_SUSPENSION",
            "The Securities and Exchange Commission ordered the temporary suspension of "
            "trading in the securities of Example Corp. pursuant to Section 12(k) for the "
            "period from 4:00 AM ET on January 15, 2026 through 11:59 PM ET on January 29, "
            "2026 because of potential manipulation.",
            "TEST", "2026-01-14",
        )
        self.assertEqual(fields["suspension_start"], "2026-01-15")
        self.assertEqual(fields["suspension_end"], "2026-01-29")
        self.assertEqual(fields["status"], "suspended")


class BenchmarkGuardTests(unittest.TestCase):
    def test_task_input_has_no_answer_fields(self):
        refs = load_references("data/ca-all-groundtruth-20261215.json")
        task = build_tasks(refs[:1])[0].as_input()
        self.assertEqual(set(task), {"task_id", "ticker", "announcement_date"})
        # The task id must not leak the GT action type via a string such as
        # "CA-stock_split_reverse-01".
        self.assertNotIn("stock_split", task["task_id"].lower())
        for forbidden in ("action_type", "required_fields", "source", "source_url",
                          "subtype", "announcement_date_basis"):
            self.assertNotIn(forbidden, task)

    def test_field_matching_normalises_ratio_and_dates(self):
        self.assertTrue(field_matches("split_ratio", {"new": 2, "old": 1},
                                       {"new": 2, "old": 1}))
        self.assertFalse(field_matches("split_ratio", {"new": 2, "old": 1},
                                       {"new": 1, "old": 2}))
        self.assertTrue(field_matches("split_ratio", {"new": 2, "old": 1}, "2-for-1"))
        self.assertTrue(field_matches("effective_date", "2025-02-07", "2025-02-07"))
        self.assertTrue(field_matches("authorization_amount", "5000000000.0", "5000000000"))

    def test_evaluator_uses_only_minimal_required_fields(self):
        ref = {
            "reference_id": "r", "action_type": "REGULAR_CASH_DIVIDEND",
            "ticker": "X", "announcement_date": "2026-01-01",
            "required_fields": {
                "amount_per_share": "0.25", "currency": "USD",
                "share_class": "COMMON", "record_date": "2026-02-01",
                "ex_date": None, "payment_date": "2026-03-01",
                "frequency": "regular", "status": "announced",
            },
            "source": {"source_type": "SEC"},
        }
        result = evaluate_reference(
            ref,
            [{"action_type": "REGULAR_CASH_DIVIDEND",
              "fields": {"amount_per_share": "0.25", "record_date": "2026-02-01",
                         "payment_date": "2026-03-01"}}],
        )
        self.assertTrue(result["event_found"])
        self.assertEqual(result["minimal_required_fields"],
                         ("amount_per_share", "record_date", "payment_date"))
        self.assertEqual(result["fields_total"], 3)
        self.assertEqual(result["fields_hit"], 3)
        self.assertEqual(result["full_fields_total"], 7)

    def test_gt_missing_minimal_field_is_not_a_retrieval_failure(self):
        ref = {
            "reference_id": "m", "action_type": "MERGER_AND_ACQUISITION",
            "ticker": "X", "announcement_date": "2026-01-01",
            "required_fields": {"cash_per_share": None, "exchange_ratio": "2.0"},
            "source": {"source_type": "SEC"},
        }
        result = evaluate_reference(ref, [{"action_type": "MERGER_AND_ACQUISITION",
                                           "fields": {"exchange_ratio": "2.0"}}])
        self.assertEqual(result["fields_total"], 1)
        self.assertEqual(result["fields_hit"], 1)
        self.assertEqual(result["gt_not_disclosed_fields"], ("cash_per_share",))
        self.assertEqual(result["field_status"]["cash_per_share"],
                         "not_disclosed_at_first_announcement")

    def test_buyback_minimal_fields_follow_actual_gt(self):
        fields = required_fields_for_reference(
            "BUYBACK_OR_TENDER", {"event_stage": "authorization"})
        self.assertEqual(fields, ("event_stage", "authorization_amount"))
        self.assertEqual(required_fields_for_reference(
            "BUYBACK_OR_TENDER", {"event_stage": "tender"}),
            ("event_stage", "authorization_amount"))
        # completion_date is absent from the current announcement-stage merger
        # references and must not be required.
        self.assertEqual(required_fields_for_reference("MERGER_AND_ACQUISITION"),
                         ("cash_per_share", "exchange_ratio"))


class TradingSuspensionTests(unittest.TestCase):
    def test_index_parser(self):
        page = (
            '<time datetime="2026-12-15T00:37:22Z" class="datetime">Dec. 14, 2026</time>'
            '<div class="release-view__respondents"><a href="https://www.sec.gov/files/'
            'litigation/suspensions/2026/34-107167.pdf">Megan Holdings Limited</a></div>'
        )
        entries = parse_entries(page)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["published"], "2026-12-14")
        self.assertIn("Megan Holdings", entries[0]["company"])


if __name__ == "__main__":
    unittest.main()
