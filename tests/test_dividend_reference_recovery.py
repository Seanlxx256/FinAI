from types import SimpleNamespace
import unittest

from d2d.ai.chunks import select_chunks
from d2d.ai.references import ReferenceInput, build_reference_prompt, rule_reference_reviews


class DividendReferenceRecovery(unittest.TestCase):
    def read(self, text, published="2031-01-04"):
        doc = SimpleNamespace(text=text, doc_id="fixture", published_at=published)
        chunks = select_chunks(text, doc.doc_id)
        events = rule_reference_reviews(ReferenceInput(chunks, *build_reference_prompt(doc, chunks, [])), published)
        for event in events:
            for field in event["field_evidence"].values():
                start, end = field["span"]
                self.assertEqual(text[start:end], field["quote"])
        return events

    def test_body_terms_outrank_distant_headlines(self):
        text = "Declares quarterly dividend. " + ("Navigation and news items. " * 100) + (
            "The board declared a dividend of US$1.25 per share of common stock. "
            "The quarterly cash dividend will be distributed February 12, 2031, "
            "to shareholders of record on January 29, 2031."
        )
        fields = self.read(text)[0]["field_evidence"]
        self.assertEqual(fields["pay_date"]["value"], "2031-02-12")
        self.assertEqual(fields["record_date"]["value"], "2031-01-29")

    def test_standalone_ex_date_and_explicit_currency_bind_into_one_event(self):
        text = ("The board declared a quarterly dividend of $1.23 per share of common stock. "
                "The dividend is payable February 12, 2031 to shareholders of record on Jan. 29, 2031. "
                "The ex-dividend date will be Jan. 28, 2031.")
        [event] = self.read(text)
        self.assertEqual(event["field_evidence"]["ex_date"]["value"],"2031-01-28")
        self.assertEqual(event["component"],"unknown")
        self.assertNotIn("currency",event["field_evidence"])
        [event] = self.read(text+" The dividend will be paid in U.S. dollars.")
        self.assertEqual(event["field_evidence"]["currency"]["value"],"USD")
        [event] = self.read(text.replace("quarterly dividend","regular quarterly dividend"))
        self.assertEqual(event["component_evidence"]["quote"],"regular quarterly dividend")
        separate = text.replace("The ex-dividend date", "About the issuer. The ex-dividend date")
        self.assertNotIn("ex_date",self.read(separate)[0]["field_evidence"])

    def test_dated_issuer_payment_schedule_needs_both_ordered_dates(self):
        sentence = ("The company will pay its next quarterly cash dividend of $0.62 per share "
                    "on February 12, 2031, to shareholders of record on January 29, 2031.")
        fields = self.read(sentence)[0]["field_evidence"]
        self.assertEqual(fields["amount"]["value"], "0.62")
        self.assertNotIn("currency", fields)
        self.assertFalse(self.read(sentence, "2031-02-03"))
        self.assertFalse(self.read("If the board approves, " + sentence))
        self.assertFalse(self.read("As announced, " + sentence))
        self.assertFalse(self.read(sentence.split(",")[0]))
        contingent = self.read(sentence + " Payment is subject to regulatory approval.")
        self.assertIn("current_declaration_unproven", contingent[0]["grounding_rejections"])

    def test_board_increase_binds_the_new_rate_and_its_own_followup(self):
        text = ("The board approved a 20% increase in its quarterly dividend, to US$0.60 per share from US$0.50 per share. "
                "The new dividend amount will be paid on February 12, 2031 to shareholders of record on January 29, 2031.")
        fields = self.read(text)[0]["field_evidence"]
        self.assertEqual(fields["amount"]["value"], "0.60")
        self.assertEqual(fields["pay_date"]["value"], "2031-02-12")
        self.assertFalse(self.read(text.replace("approved", "considered")))
        self.assertFalse(self.read(text.replace("new dividend", "special dividend")))
        self.assertFalse(self.read(text.replace("from US$0.50", "and US$0.50")))

    def test_common_class_scope_remains_a_hold(self):
        text = ("The board declared a cash dividend of US$1.25 per share on Class A common stock and "
                "Class B common stock, payable February 12, 2031 to shareholders of record on January 29, 2031.")
        event = self.read(text)[0]
        self.assertEqual(event["field_evidence"]["amount"]["value"], "1.25")
        self.assertIn("security_class_unresolved", event["grounding_rejections"])
        self.assertFalse(self.read(text.replace("Class B common stock", "preferred shares")))

    def test_declared_rate_is_bound_separately_from_a_prior_dividend_comparison(self):
        text = ("The board declared a quarterly dividend of $1.65 per share on the outstanding shares "
                "of common stock, an increase from the prior quarterly dividend of $1.50 per share. "
                "The dividend is payable on February 12, 2031 to stockholders of record on January 29, 2031.")
        fields=self.read(text)[0]["field_evidence"]
        self.assertEqual(fields["amount"]["value"],"1.65")
        self.assertEqual(fields["pay_date"]["value"],"2031-02-12")
        self.assertEqual(fields["record_date"]["value"],"2031-01-29")
        self.assertFalse(self.read(text.replace("an increase from the prior quarterly dividend","and a special dividend")))

    def test_annualized_recap_does_not_interrupt_current_payment_binding(self):
        text=("The board declared a quarterly dividend of $1.25 per share of common stock. "
              "Today’s action is consistent with the issuer’s previously announced increase in its annualized dividend to $5.00 per share. "
              "This dividend is payable on February 12, 2031 to shareholders of record on January 29, 2031.")
        fields=self.read(text)[0]["field_evidence"]
        self.assertEqual(fields["amount"]["value"],"1.25")
        self.assertEqual(fields["pay_date"]["value"],"2031-02-12")
        self.assertFalse(self.read(text.replace("to $5.00 per share.", "to $5.00 per share, subject to approval.")))
