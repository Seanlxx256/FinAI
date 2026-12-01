import json
import unittest

from d2d.ai.references import REFERENCE_SCHEMA_VERSION, build_reference_prompt, resolve_reference_output
from d2d.content.parse import parse_document
from test_ai_shadow import make_doc


def review(text, events, tables=()):
    _, _, sources, _ = build_reference_prompt(
        make_doc(text), [{"text": text, "start": 0}], tables)
    return resolve_reference_output(
        json.dumps({"schema_version": REFERENCE_SCHEMA_VERSION, "events": events}), sources)


class TestReferenceReview(unittest.TestCase):
    def test_equal_dates_in_two_columns_keep_distinct_spans(self):
        html = b"""<p>Regular Monthly Dividends</p><table>
        <tr><th>Ex-Dividend Date</th><th>Record Date</th><th>Payment Date</th><th>Amount Per Share</th></tr>
        <tr><td>1/8/2027</td><td>1/8/2027</td><td>1/15/2027</td><td>$0.27</td></tr>
        <tr><td>2/5/2027</td><td>2/5/2027</td><td>2/12/2027</td><td>$0.30</td></tr>
        <tr><td colspan="3">Total:</td><td>$0.57</td></tr></table>"""
        parsed = parse_document(html, content_type="text/html")
        selection = [{"table_id": "t1", "row_id": row, "component": "regular"} for row in ("r1", "r2", "r3")]
        ok, errors, events = review(parsed["text"], selection, parsed["tables"])
        self.assertTrue(ok, errors)
        early, late, total = events
        fields = early["field_evidence"]
        self.assertEqual(fields["amount"]["value"], "0.27")
        self.assertEqual(late["field_evidence"]["amount"]["value"], "0.30")
        self.assertEqual(late["field_evidence"]["pay_date"]["value"], "2027-02-12")
        self.assertEqual(fields["ex_date"]["source"]["column_id"], "c1")
        self.assertEqual(fields["record_date"]["source"]["column_id"], "c2")
        self.assertNotEqual(fields["ex_date"]["span"], fields["record_date"]["span"])
        for field in fields.values():
            start, end = field["span"]
            self.assertEqual(parsed["text"][start:end], field["quote"])
        self.assertNotIn("currency", fields)
        self.assertIn("event_fields_insufficient", total["grounding_rejections"])

    def test_invalid_proposals_do_not_erase_valid_siblings(self):
        text = ("The board declared a cash dividend of $0.27 per share. "
                "The dividend is payable on November 16, 2026.")
        correct = {"paragraph_id": "p1", "component": "regular"}
        selection = [dict(correct, paragraph_id="p99"), correct, dict(correct, pay_date="2026-11-17")]
        ok, errors, events = review(text, selection)
        self.assertTrue(ok)
        self.assertEqual(len(errors), 2)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["field_evidence"]["pay_date"]["value"], "2026-11-16")

    def test_ambiguous_date_does_not_erase_other_fields(self):
        text = ("The board declared a cash dividend of $0.27 per share, payable on November 16, 2026, "
                "with a record date of November 12, 2026 or a record date of November 13, 2026.")
        ok, errors, events = review(text, [{"paragraph_id": "p1", "component": "regular"}])
        self.assertTrue(ok, errors)
        self.assertEqual(events[0]["field_errors"], {"record_date": "ambiguous_date"})
        self.assertEqual(set(events[0]["field_evidence"]), {"amount", "pay_date"})
