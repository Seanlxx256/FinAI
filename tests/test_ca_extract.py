import unittest

from d2d.sources.ca_extract import merger_fields, spin_fields, split_fields

CRWD = ("On June 3, 2026, the Company announced that its Board of Directors had approved a "
        "four-for-one stock split of the Company's outstanding shares of Class A common stock, "
        "to be effected in the form of a stock dividend. Each stockholder of record at the close "
        "of business on June 25, 2026 (the \"record date\"), will receive, after the close of "
        "business on July 1, 2026, three additional shares for every share held on the record "
        "date, and trading is expected to begin on a split-adjusted basis on July 2, 2026.")

NVDA = ("The Company announced a ten-for-one stock split, effective on June 10, 2024, for "
        "stockholders of record on June 6, 2024.")

MERGER = ("The Company completed the acquisition of Silo AI Oy on August 9, 2024, for "
          "approximately $665 million in cash.")

SPIN = ("The Company completed the spin-off of Solventum Corporation on April 1, 2024, "
        "distributing shares to stockholders of record on March 19, 2024.")


class SplitExtractionTests(unittest.TestCase):
    def test_ratio_and_roles_from_one_sentence(self):
        fields = split_fields(CRWD)
        self.assertEqual(fields["new_per_old"], "4-for-1")
        self.assertEqual(fields["announcement_date"], "2026-06-03")
        self.assertEqual(fields["record_date"], "2026-06-25")
        self.assertEqual(fields["effective_date"], "2026-07-01")
        self.assertEqual(fields["market_effective_date"], "2026-07-02")

    def test_word_numbers_are_supported(self):
        fields = split_fields(NVDA)
        self.assertEqual(fields["new_per_old"], "10-for-1")
        self.assertEqual(fields["effective_date"], "2024-06-10")
        self.assertEqual(fields["record_date"], "2024-06-06")


class AnchorTests(unittest.TestCase):
    def test_anchor_ignores_an_earlier_split(self):
        text = ("In July 2021 the Company completed a four-for-one stock split, effective "
                "July 20, 2021, for stockholders of record on July 12, 2021. In May 2024 the "
                "Company announced a ten-for-one stock split, effective June 10, 2024, for "
                "stockholders of record on June 6, 2024.")
        fields = split_fields(text, anchor="2024-05-22")
        self.assertEqual(fields["new_per_old"], "10-for-1")
        self.assertEqual(fields["effective_date"], "2024-06-10")
        self.assertEqual(fields["record_date"], "2024-06-06")


class MergerSpinTests(unittest.TestCase):
    def test_merger_target_amount_and_completion(self):
        fields = merger_fields(MERGER)
        self.assertEqual(fields.get("target"), "Silo AI Oy")
        self.assertIn("665", fields.get("cash_consideration", ""))

    def test_spin_off_child_and_completion(self):
        fields = spin_fields(SPIN)
        self.assertEqual(fields.get("child_name"), "Solventum Corporation")
        self.assertEqual(fields.get("completion_date"), "2024-04-01")


if __name__ == "__main__":
    unittest.main()

class MergerBindingTests(unittest.TestCase):
    def test_target_without_legal_suffix(self):
        fields = merger_fields("On January 14, 2026, the Company completed the acquisition of Autus Valve Technologies for $35.1 million in cash.")
        self.assertEqual(fields.get("target"), "Autus Valve Technologies")
        self.assertIn("35.1 million", fields.get("cash_consideration", ""))
        self.assertEqual(fields.get("completion_date"), "2026-01-14")

    def test_gt_alias_parenthetical(self):
        fields = merger_fields("The Company completed the acquisition of 1Life Healthcare, Inc. (One Medical) for approximately $3.5 billion.")
        self.assertEqual(fields.get("target"), "1Life Healthcare, Inc")
        self.assertIn("3.5 billion", fields.get("cash_consideration", ""))

class MergerAnchorTests(unittest.TestCase):
    def test_anchor_picks_the_deal_closest_to_completion(self):
        text = ("In 2022, the Company completed the acquisition of Old Co on February 14, 2022 for $1.2 billion. "
                "On January 14, 2026, the Company completed the acquisition of Autus Valve Technologies for $35.1 million in cash.")
        fields = merger_fields(text, anchor="2026-02-06")
        self.assertEqual(fields.get("target"), "Autus Valve Technologies")
        self.assertIn("35.1 million", fields.get("cash_consideration", ""))
        self.assertEqual(fields.get("completion_date"), "2026-01-14")

    def test_all_caps_heading_is_not_a_target(self):
        fields = merger_fields("The Company completed the acquisition of INTANGIBLE ASSETS on February 22, 2023 for $3.5 billion.")
        self.assertNotEqual(fields.get("target"), "INTANGIBLE ASSETS")

class MergerParagraphFallbackTests(unittest.TestCase):
    def test_cash_and_completion_in_neighbouring_sentence(self):
        text = ("On September 22, 2014, AutoZone announced it completed the acquisition of "
                "Interamerican Motor Corporation. The purchase price was $75.7 million, net of cash acquired.")
        fields = merger_fields(text, anchor="2014-09-27")
        self.assertEqual(fields.get("target"), "Interamerican Motor Corporation")
        self.assertIn("75.7 million", fields.get("cash_consideration", ""))
        self.assertEqual(fields.get("completion_date"), "2014-09-22")

class MergerSentenceSplitTests(unittest.TestCase):
    def test_inc_period_does_not_split_the_sentence(self):
        text = ("On February 22, 2023, Amazon.com, Inc. completed the acquisition of "
                "1Life Healthcare, Inc. (One Medical) for approximately $3.5 billion.")
        fields = merger_fields(text, anchor="2023-02-22")
        self.assertEqual(fields.get("completion_date"), "2023-02-22")
        self.assertTrue(fields.get("target", "").startswith("1Life Healthcare"))
        self.assertIn("3.5 billion", fields.get("cash_consideration", ""))

class MergerCrossDocumentTests(unittest.TestCase):
    def test_confirmation_filing_beats_older_deal(self):
        from d2d.sources.ca_extract import pick_merger
        candidates = [
            ("2023-02-03", {"target": "MGM Holdings Inc", "cash_consideration": "$6.1 billion", "completion_date": "2022-04-01"}),
            ("2023-04-28", {"target": "1Life Healthcare, Inc", "cash_consideration": "$3.5 billion", "completion_date": "2023-02-22"}),
        ]
        chosen = pick_merger(candidates, "2023-02-22")
        self.assertEqual(chosen.get("target"), "1Life Healthcare, Inc")
        self.assertEqual(chosen.get("completion_date"), "2023-02-22")

    def test_no_candidate_within_window(self):
        from d2d.sources.ca_extract import pick_merger
        candidates = [("2014-10-27", {"target": "AutoAnything", "completion_date": "2012-12-19"})]
        self.assertEqual(pick_merger(candidates, "2014-09-27"), {})

class AcquiredVerbTests(unittest.TestCase):
    def test_we_acquired_sentence_binds_completion(self):
        text = ("On February 22, 2023, we acquired 1Life Healthcare, Inc. (\u201cOne Medical\u201d), for cash consideration "
                "of approximately $3.5 billion, net of cash acquired.")
        fields = merger_fields(text, anchor="2023-02-22")
        self.assertEqual(fields.get("target"), "1Life Healthcare, Inc")
        self.assertIn("3.5 billion", fields.get("cash_consideration", ""))
        self.assertEqual(fields.get("completion_date"), "2023-02-22")

class AcronymTargetTests(unittest.TestCase):
    def test_imc_expands_to_full_name(self):
        text = ("On September 22, 2014, AutoZone completed the acquisition of IMC for $75.7 million. "
                "Interamerican Motor Corporation (\u201cIMC\u201d) is a distributor of import auto parts.")
        fields = merger_fields(text, anchor="2014-09-27")
        self.assertEqual(fields.get("target"), "Interamerican Motor Corporation")

class CashPortionTests(unittest.TestCase):
    def test_cash_consideration_wins_over_total_consideration(self):
        text = ("In February 2026, we completed the acquisition of Acme for total consideration of $128.9 million, "
                "which included cash consideration of $35.1 million and was funded using our existing cash.")
        fields = merger_fields(text, anchor="2026-02-06")
        self.assertIn("35.1 million", fields.get("cash_consideration", ""))

class ForwardSplitTests(unittest.TestCase):
    def test_forward_split_ratio_is_extracted(self):
        fields = split_fields("On November 7, 2024, the Company announced a four-for-one forward stock split.", anchor="2024-11-07")
        self.assertEqual(fields.get("new_per_old"), "4-for-1")
        fields2 = split_fields("The Company announced a ten-for-one forward stock split, or the Stock Split.", anchor="2024-05-22")
        self.assertEqual(fields2.get("new_per_old"), "10-for-1")

class SpinCompletionTests(unittest.TestCase):
    def test_picks_completion_closest_to_anchor(self):
        from d2d.sources.ca_extract import pick_spin_completion
        self.assertEqual(pick_spin_completion(["2023-08-30", "2023-08-23", "2023-08-21"], "2023-08-23"), "2023-08-23")
        self.assertEqual(pick_spin_completion(["2025-02-24", "2025-02-21", "2025-02-26"], "2025-02-21"), "2025-02-21")

class SplitDateRoleTests(unittest.TestCase):
    def test_market_effective_from_trading_sentence(self):
        text = ("On November 7, 2024, the Company announced a four-for-one forward stock split. "
                "Prior to market open on December 4, 2024, trading is expected to commence on a split-adjusted basis.")
        fields = split_fields(text, anchor="2024-12-03")
        self.assertEqual(fields.get("new_per_old"), "4-for-1")
        self.assertEqual(fields.get("market_effective_date"), "2024-12-04")

    def test_record_holder_beats_dividend_record_date(self):
        text = ("The Company announced a ten-for-one forward stock split. "
                "Each record holder of common stock as of the close of market on Thursday, June 6, 2024 will receive nine additional shares. "
                "The increased dividend will be paid on Friday, June 28, 2024, to all shareholders of record on Tuesday, June 11, 2024. "
                "Trading is expected to commence on a split-adjusted basis at market open on Monday, June 10, 2024.")
        fields = split_fields(text, anchor="2024-05-22")
        self.assertEqual(fields.get("record_date"), "2024-06-06")
        self.assertEqual(fields.get("market_effective_date"), "2024-06-10")
