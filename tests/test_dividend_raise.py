import unittest
from d2d.ai.chunks import select_chunks
from d2d.ai.references import ReferenceInput, build_reference_prompt, rule_reference_reviews
from d2d.model import SourceDocument, SourceType


class RaisedDividend(unittest.TestCase):
    sentence = ("Issuer raised its quarterly ordinary dividend by 11% to $0.93 per share, "
                "effective with the fourth-quarter dividend, payable Dec. 1, 2026, "
                "to stockholders of record at the close of business on Nov. 16, 2026.")

    def reviews(self, text, publication="2026-11-05"):
        doc = SourceDocument("doc", "https://issuer.test/release", SourceType.ISSUER, "", 200, True, text=text)
        chunks = select_chunks(text, doc.doc_id)
        return rule_reference_reviews(ReferenceInput(chunks, *build_reference_prompt(doc, chunks, [])), publication)

    def test_rate_and_dates_preserve_source_offsets_despite_adjacent_eps(self):
        text = "Reported earnings per share of $3.34. " + self.sentence
        event, = self.reviews(text)
        fields = event["field_evidence"]
        self.assertEqual({k:v["value"] for k,v in fields.items()},
                         {"amount":"0.93","pay_date":"2026-12-01","record_date":"2026-11-16"})
        self.assertEqual(event["grounding_rejections"], [])
        for field in fields.values():
            self.assertEqual(text[slice(*field["span"])],field["quote"])

    def test_historical_conditional_or_unrelated_payment_is_not_accepted(self):
        for phrase in ["Previously, ", "If approved, ", "The board denied that "]:
            with self.subTest(phrase=phrase):
                self.assertFalse(self.reviews(phrase+self.sentence))

    def test_from_to_increase_selects_the_new_rate(self):
        text = ("The board of directors declared an increase in the company's quarterly cash dividend "
                "from $1.73 per share to $1.82 per share, payable on February 16, 2027 "
                "to shareholders of record as of January 15, 2027.")
        event, = self.reviews(text)
        fields = event["field_evidence"]
        self.assertEqual({k: v["value"] for k, v in fields.items()},
                         {"amount": "1.82", "pay_date": "2027-02-16", "record_date": "2027-01-15"})
        self.assertFalse(self.reviews(self.sentence.replace("effective with the fourth-quarter dividend", "with a bond coupon")))
        self.assertTrue(self.reviews(self.sentence, "2026-12-10")[0]["grounding_rejections"])


class InstallmentDividend(unittest.TestCase):
    def test_two_installments_generalise_across_issuers(self):
        from d2d.extract import extract_installments
        disney = ("the board declared a dividend of $2.00 per share, payable in two installments of $1.00 per share "
                  "on January 22, 2027 (record date December 16, 2026) and on July 13, 2027 (record date June 11, 2027).")
        installments = extract_installments(disney)
        self.assertEqual([{k: item[k] for k in ("amount", "record_date", "pay_date")}
                          for item in installments], [
            {"amount": "1", "record_date": "2026-12-16", "pay_date": "2027-01-22"},
            {"amount": "1", "record_date": "2027-06-11", "pay_date": "2027-07-13"},
        ])
        self.assertEqual([(i["declaration_total"], i["installment_count"], i["installment_number"])
                          for i in installments], [("2", 2, 1), ("2", 2, 2)])
        four = ("declared a quarterly dividend of $4.00 per share, payable in four installments of $1.00 per share "
                "on March 1, 2027 (record date February 10, 2027) and on June 1, 2027 (record date May 10, 2027) "
                "and on September 1, 2027 (record date August 10, 2027) and on December 1, 2027 (record date November 10, 2027).")
        self.assertEqual(len(extract_installments(four)), 4)

    def test_plain_dividend_is_not_an_installment(self):
        from d2d.extract import extract_installments
        self.assertEqual(extract_installments("declared a dividend of $0.25 per share payable in June 2027."), [])


class RecordDatePhrasing(unittest.TestCase):
    def test_clock_time_parenthetical_is_not_a_date(self):
        from d2d.extract import extract_dividend_fields
        text = ("The dividend is payable on September 30, 2026 to stockholders of record at the close of "
                "business (5:00 p.m. Eastern Time) on September 2, 2026.")
        fields = {f.field_name: str(f.value) for f in extract_dividend_fields(text)}
        self.assertEqual(fields.get("record_date"), "2026-09-02")
