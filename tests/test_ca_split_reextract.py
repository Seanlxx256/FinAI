import unittest

from d2d.ca_split_reextract import (
    apply_split_reextract,
    extract_split_fields,
    extract_supplemental_exdate,
)


def pred(**fields):
    return {"action_type": "STOCK_SPLIT_REVERSE", "fields": dict(fields),
            "field_status": {}, "field_basis": {}, "quotes": {}}


class SplitReextractTests(unittest.TestCase):
    def test_reverse_effective_date_tnfa(self):
        text = (
            "The reverse stock split will become effective at 4:05 p.m. Eastern Standard Time on Wednesday, "
            "February 14, 2024. MyMD's common stock will begin trading on a split-adjusted basis when the market "
            "opens on Thursday, February 15, 2024."
        )
        out, changed = apply_split_reextract(pred(split_ratio="1-for-30", split_direction="reverse",
                                                  ex_date="2024-02-15"), text)
        self.assertEqual(out["fields"]["ex_date"], "2024-02-14")
        self.assertIn("ex_date", changed)

    def test_finra_daily_list_next_business_day_lmed(self):
        text = (
            "LataMed AI Corp. (OTC: LMED) today announced that its previously announced 5-for-1 forward stock split "
            "has become effective at the opening of trading following publication of the corporate action on the "
            "FINRA Daily List dated July 14, 2026. The common stock will begin trading today under the temporary symbol LMEDD."
        )
        out, _ = apply_split_reextract(pred(split_ratio="5-for-1", split_direction="forward", ex_date="2026-07-14"), text)
        self.assertEqual(out["fields"]["ex_date"], "2026-07-15")

    def test_stock_dividend_record_date_effective_time_yosh(self):
        text = (
            "Yoshiharu announced a 4-for-1 forward stock split. At the Effective Time of the Forward Stock Split, "
            "each holder of one share of Class A Common Stock outstanding on July 28, 2025, the record date for the "
            "stock split, will receive a dividend of three additional shares. The additional shares are expected to be "
            "distributed after market close on July 30, 2025, and trading begins on a post-split basis on July 31, 2025."
        )
        out, _ = apply_split_reextract(pred(split_ratio="4-for-1", split_direction="forward", ex_date="2025-07-31"), text)
        self.assertEqual(out["fields"]["ex_date"], "2025-07-28")

    def test_trading_date_forwards_coke_and_cspi(self):
        coke = (
            "The Board approved a 10-for-1 split of the Company's Common Stock. Stockholders of record on May 16, 2025 "
            "will have 9 additional shares reflected on or about May 23, 2025. Trading is expected to begin on a "
            "split-adjusted basis on or about May 27, 2025."
        )
        out, _ = apply_split_reextract(pred(split_ratio="10-for-1", split_direction="forward", ex_date="2025-05-23"), coke)
        self.assertEqual(out["fields"]["ex_date"], "2025-05-27")
        cspi = (
            "CSP Inc. announced a two-for-one (2-for-1) stock split in the form of a 100% stock dividend. Each "
            "stockholder of record on March 6, 2024 will receive one additional share. The distribution date will be "
            "March 20, 2024. CSPi's Common Stock is expected to trade on a post-split basis at the market open on March 21, 2024."
        )
        out, _ = apply_split_reextract(pred(split_ratio="2-for-1", split_direction="forward", ex_date="2024-03-06"), cspi)
        self.assertEqual(out["fields"]["ex_date"], "2024-03-21")

    def test_missing_ratio_and_direction_aemd_dfLI(self):
        aemd = (
            "Aethlon Medical filed a Certificate of Amendment authorizing a 1-for-5 reverse stock split. The Reverse "
            "Stock Split will become effective as of 10:00 a.m. Eastern Time on July 31, 2026. The Common Stock will "
            "begin trading on a split-adjusted basis when the market opens on August 4, 2026."
        )
        out, changed = apply_split_reextract(pred(split_ratio=None, split_direction=None, ex_date="2026-08-04"), aemd)
        self.assertEqual(out["fields"]["split_ratio"], "1-for-5")
        self.assertEqual(out["fields"]["split_direction"], "reverse")
        self.assertEqual(out["fields"]["ex_date"], "2026-07-31")
        self.assertIn("split_ratio", changed)
        dfli = (
            "Dragonfly Energy approved a reverse stock split at a ratio of 1-for-8. The Reverse Stock Split will "
            "become effective as of 12:01 a.m., Pacific Time, on October 12, 2026."
        )
        out, _ = apply_split_reextract(pred(split_ratio=None, split_direction=None, ex_date="2026-10-12"), dfli)
        self.assertEqual(out["fields"]["split_ratio"], "1-for-8")
        self.assertEqual(out["fields"]["split_direction"], "reverse")

    def test_ratio_prefers_approved_over_range_sgn(self):
        text = (
            "The Certificate authorizes one or more reverse stock splits at a ratio ranging from any whole number "
            "between 1-for-2 and 1-for-100. On November 5, 2024, the Board unanimously approved a 1-for-48 reverse "
            "stock split effective on November 16, 2024. The common stock will begin trading on the NYSE American "
            "when the market opens on November 18, 2024."
        )
        out, _, _, _ = extract_split_fields(text)
        self.assertEqual(out["split_ratio"], "1-for-48")
        self.assertEqual(out["ex_date"], "2024-11-16")

    def test_supplemental_8k_hbia_date(self):
        text = (
            "FORM 8-K CURRENT REPORT Pursuant to Section 13 OR 15(d) of The Securities Exchange Act of 1934 "
            "May 15, 2026 Date of Report (date of earliest event reported) HILLS BANCORPORATION. Articles of Amendment "
            "to the Restated Articles of Incorporation were filed with the Iowa Secretary of State to effect the "
            "Amendment on May 15, 2026. The Amendment effects a two-for-one split of each issued and outstanding share "
            "(the \"Stock Split\")."
        )
        d, quote = extract_supplemental_exdate(text)
        self.assertEqual(d, "2026-05-15")
        self.assertIn("May 15, 2026", quote)
        self.assertEqual(extract_supplemental_exdate("no split mentioned here"), (None, ""))

    def test_idempotent_and_non_split_unchanged(self):
        text = "The Board approved a 1-for-5 reverse stock split effective on July 31, 2026."
        out1, _ = apply_split_reextract(pred(split_ratio=None, split_direction=None, ex_date=None), text)
        out2, changed2 = apply_split_reextract(out1, text)
        self.assertEqual(changed2, [])
        self.assertEqual(out2, out1)
        other = {"action_type": "REGULAR_CASH_DIVIDEND", "fields": {}, "field_status": {}, "field_basis": {}, "quotes": {}}
        self.assertEqual(apply_split_reextract(other, text), (other, []))


if __name__ == "__main__":
    unittest.main()
