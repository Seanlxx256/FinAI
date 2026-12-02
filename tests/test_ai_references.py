import json
import unittest

from d2d.ai.references import REFERENCE_SCHEMA_VERSION, build_reference_prompt, resolve_reference_output
from d2d.content.parse import parse_document
from d2d.extract import extract_dividend_table
from test_ai_shadow import make_doc


def review(text, events, tables=(), *, published_at=None):
    doc = make_doc(text)
    if published_at is not None:
        doc.published_at = published_at
    _, _, sources, _ = build_reference_prompt(
        doc, [{"text": text, "start": 0}], tables)
    return resolve_reference_output(
        json.dumps({"schema_version": REFERENCE_SCHEMA_VERSION, "events": events}), sources)


class TestReferenceReview(unittest.TestCase):
    def test_multilevel_headers_and_spans_feed_both_routes(self):
        html = """<p>Regular cash dividends</p><table><thead>
        <tr><th rowspan="2" colspan="2">Record Date</th><th colspan="4">Payment details</th></tr>
        <tr><th colspan="2">Payment Date</th><th colspan="2">Amount Per Share</th></tr></thead><tbody>
        <tr><td colspan="2">1/8/2027</td><td colspan="2">1/15/2027</td><td colspan="2">$0.27</td></tr>
        <tr><td colspan="4">Total:</td><td colspan="2">$0.27</td></tr></tbody></table>"""
        parsed = parse_document(html.encode(), content_type="text/html")
        _, errors, results = review(parsed["text"], [{"table_id": "t1", "row_id": "r1", "component": "regular"}],
                                    parsed["tables"])
        row = results[0]
        self.assertEqual(errors, [])
        self.assertEqual(row["grounding_rejections"], [])
        fields = row["field_evidence"]
        self.assertEqual(fields["record_date"]["column_range"], [1, 2])
        self.assertEqual(fields["pay_date"]["column_range"], [3, 4])
        self.assertEqual(fields["amount"]["column_range"], [5, 6])
        self.assertEqual(fields["amount"]["header_evidence"]["quote"], "Amount Per Share")
        self.assertNotIn("currency", fields)
        legacy = {e.field_name: str(e.value) for e in extract_dividend_table(html, parsed["text"])}
        self.assertEqual(legacy["distribution_amount"], fields["amount"]["value"])
        self.assertEqual(legacy["record_date"], fields["record_date"]["value"])
        self.assertEqual(legacy["pay_date"], fields["pay_date"]["value"])

    def test_repeated_cell_text_stays_at_each_original_source(self):
        table = """<table><tr><th>Record Date</th><th>Pay Date</th><th>Amount Per Share</th></tr>
        <tr><td>1/8/2027</td><td>1/15/2027</td><td>$0.27</td></tr></table>"""
        html = f"<p>1/8/2027 1/15/2027 $0.27</p>{table}{table}"
        parsed = parse_document(html.encode(), content_type="text/html")
        events = [{"table_id": table_id, "row_id": "r1", "component": "regular"} for table_id in ("t1", "t2")]
        _, errors, results = review(parsed["text"], events, parsed["tables"])
        self.assertEqual(errors, [])
        observed = [r["field_evidence"]["amount"]["span"][0] for r in results]
        all_positions = [i for i in range(len(parsed["text"])) if parsed["text"].startswith("$0.27", i)]
        self.assertEqual(observed, all_positions[1:])

    def test_a_cell_crossing_date_roles_is_not_reused_for_both_dates(self):
        html = b"""<table><tr><th>Record Date</th><th>Pay Date</th><th>Amount Per Share</th></tr>
        <tr><td colspan="2">1/8/2027</td><td>$0.27</td></tr></table>"""
        parsed = parse_document(html, content_type="text/html")
        _, errors, results = review(parsed["text"], [{"table_id": "t1", "row_id": "r1", "component": "regular"}],
                                    parsed["tables"])
        self.assertEqual(errors, [])
        row = results[0]
        self.assertEqual(set(row["field_evidence"]), {"amount"})
        self.assertEqual(row["field_errors"], {
            "record_date": "cell_crosses_event_or_field_boundaries",
            "pay_date": "cell_crosses_event_or_field_boundaries",
        })
        self.assertIn("event_fields_insufficient", row["grounding_rejections"])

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

    def test_linked_amount_and_payment_keep_independent_spans(self):
        cases = [
            ("The board declared a quarterly cash dividend. A quarterly cash dividend of $0.12 "
             "per common share will be paid on March 2, 2026, to stockholders of record on February 20, 2026.",
             "regular", "0.12", "2026-03-02", "2026-02-20", 2),
            ("The board declared a special cash dividend of $2.00 per share. "
             "The Company's total cash outlay for this special dividend will be approximately $19 million. "
             "The dividend will be paid on January 8, 2027, to shareholders of record on November 17, 2026.",
             "special", "2.00", "2027-01-08", "2026-11-17", 2),
            ("The IBM board of directors approved a regular quarterly cash dividend of $1.69 per common share, "
             "to stockholders of record on November 10, 2026. With payment of the December 10, 2026 dividend, "
             "IBM will have paid consecutive quarterly dividends every year since 1916.",
             "regular", "1.69", "2026-12-10", "2026-11-10", 2),
        ]
        for text, component, amount, pay, record, spans in cases:
            with self.subTest(component=component, amount=amount):
                ok, errors, rows = review(text, [{"paragraph_id": "p1", "component": component}],
                                          published_at="2026-02-01")
                self.assertTrue(ok)
                self.assertEqual(errors, [])
                row = rows[0]
                self.assertEqual(row["grounding_rejections"], [])
                self.assertEqual(len(row["binding_spans"]), spans)
                self.assertEqual({k: f["value"] for k, f in row["field_evidence"].items()},
                                 {"amount": amount, "pay_date": pay, "record_date": record})
                for field in row["field_evidence"].values():
                    start, end = field["span"]
                    self.assertEqual(text[start:end], field["quote"])
                    self.assertTrue(any(a <= start < end <= b for a, b in row["binding_spans"]))

    def test_stops_at_distinct_declarations_historical_text_and_class_changes(self):
        anchor = "The board declared a regular cash dividend of $0.27 per share. "
        continuations = [
            "Another issuer held a meeting. The dividend is payable on December 10, 2026.",
            "The dividend was previously announced. The dividend is payable on December 10, 2026.",
            "The special dividend will be paid on December 10, 2026.",
            "The dividend will be paid on December 10, 2026 by a different issuer.",
            "The dividend is payable on December 10, 2026, to preferred holders.",
            "The dividend is payable on December 10, 2026, to holders of Class A common stock.",
            "The dividend is payable on December 10, 2026 and the supplemental distribution will be paid on December 15, 2026.",
            "The board declared a special cash dividend of $0.45 per share. "
            "The dividend is payable on December 10, 2026.",
        ]
        for text in continuations:
            with self.subTest(continuation=text):
                _, _, rows = review(anchor + text, [{"paragraph_id": "p1", "component": "regular"}])
                self.assertEqual(set(rows[0]["field_evidence"]), {"amount"})
                self.assertIn("event_fields_insufficient", rows[0]["grounding_rejections"])
        _, _, rows = review(anchor + continuations[-1], [{"paragraph_id": "p2", "component": "special"}])
        self.assertEqual(set(rows[0]["field_evidence"]), {"amount"})

    def test_withholds_conflicting_payment_without_losing_other_fields(self):
        text = ("The board declared a regular cash dividend of $0.27 per share, payable on November 16, 2026, "
                "to stockholders of record on November 12, 2026. The dividend is payable on November 18, 2026.")
        _, _, rows = review(text, [{"paragraph_id": "p1", "component": "regular"}])
        self.assertEqual(rows[0]["field_errors"], {"pay_date": "ambiguous_date"})
        self.assertEqual(set(rows[0]["field_evidence"]), {"amount", "record_date"})

    def test_qualification_keeps_fields_under_review(self):
        text = ("The board declared a regular cash dividend of $0.27 per share, payable on November 16, 2026, "
                "to stockholders of record on November 12, 2026. Payment remains subject to board approval.")
        _, _, rows = review(text, [{"paragraph_id": "p1", "component": "regular"}])
        self.assertEqual(rows[0]["field_errors"]["binding"], "conditional_or_cancelled_followup")
        self.assertIn("current_declaration_unproven", rows[0]["grounding_rejections"])

    def test_stitched_earlier_payment_is_not_a_new_announcement(self):
        text = ("The board declared a regular cash dividend of $0.27 per share. "
                "The dividend is payable on November 16, 2026 to stockholders of record on November 12, 2026.")
        doc = make_doc(text)
        doc.published_at = "2026-11-20"
        _, _, sources, _ = build_reference_prompt(doc, [{"text": text, "start": 0}], [])
        _, _, rows = resolve_reference_output(
            json.dumps({"schema_version": REFERENCE_SCHEMA_VERSION,
                        "events": [{"paragraph_id": "p1", "component": "regular"}]}), sources)
        self.assertEqual(rows[0]["field_evidence"]["pay_date"]["value"], "2026-11-16")
        self.assertIn("current_declaration_unproven", rows[0]["grounding_rejections"])

    def test_dual_amount_and_transfer_register_have_separate_pins(self):
        text = ("The Board declared a regular dividend of two dollars and thirty-five cents (US$2.35) per share, "
                "payable on December 10, 2026, to holders of common shares as listed on the stock transfer records "
                "of the issuer at the close of business on November 18, 2026.")
        _, _, rows = review(text, [{"paragraph_id": "p1", "component": "regular"}])
        fields = rows[0]["field_evidence"]
        self.assertEqual({k: row["value"] for k, row in fields.items()}, {
            "amount": "2.35", "currency": "USD", "record_date": "2026-11-18", "pay_date": "2026-12-10",
        })
        for row in fields.values():
            start, end = row["span"]
            self.assertEqual(text[start:end], row["quote"])
        conflicting = text.replace("US$2.35", "US$2.53")
        _, _, rows = review(conflicting, [{"paragraph_id": "p1", "component": "regular"}])
        self.assertEqual(rows[0]["field_errors"]["amount"], "written_numeric_amount_conflict")
        self.assertEqual(rows[0]["field_evidence"], {})

    def test_completed_board_authorization_and_cash_payment_date(self):
        declaration = ("The Board of Directors authorized a regular dividend in the amount of $0.42 per share, "
                       "payable in cash on December 15, 2026, to holders of record as of November 30, 2026")
        selection = [{"paragraph_id": "p1", "component": "regular"}]
        _, _, rows = review(declaration + ".", selection)
        self.assertEqual(rows[0]["grounding_rejections"], [])
        self.assertEqual(rows[0]["field_evidence"]["pay_date"]["value"], "2026-12-15")
        for unproven in (
            "If " + declaration + ".",
            declaration + ", subject to shareholder approval.",
            declaration.replace("a regular dividend", "a preferred dividend") + ".",
            "The Board has authorized a repurchase program for common stock and described a prior dividend of "
            "$0.42 per share, payable in cash on December 15, 2026, to holders of record on November 30, 2026.",
        ):
            with self.subTest(unproven=unproven):
                _, _, rows = review(unproven, selection)
                self.assertTrue(rows[0]["grounding_rejections"])

    def test_from_rate_is_comparison_and_additional_rate_remains_ambiguous(self):
        text = ("The Board declared an increase in its common stock monthly cash dividend "
                "to $0.2740 per share from $0.2715 per share. "
                "The dividend is payable on December 15, 2026, to holders of record on November 30, 2026.")
        selection = [{"paragraph_id": "p1", "component": "regular"}]
        _, _, rows = review(text, selection)
        fields = rows[0]["field_evidence"]
        self.assertEqual(fields["amount"]["value"], "0.2740")
        self.assertEqual(fields["pay_date"]["value"], "2026-12-15")
        self.assertNotIn("0.2715", fields["amount"]["quote"])
        ambiguous = text.replace("from $0.2715 per share", "and a special dividend of $0.2715 per share")
        _, _, rows = review(ambiguous, selection)
        self.assertEqual(rows[0]["field_errors"]["amount"], "ambiguous_per_share_rate")
        self.assertNotIn("amount", rows[0]["field_evidence"])

    def test_transfer_reference_without_holder_cutoff_is_not_a_record_date(self):
        text = ("The Board declared a regular dividend of $0.55 per share, payable on December 15, 2026. "
                "The transfer records were reviewed on November 30, 2026.")
        _, _, rows = review(text, [{"paragraph_id": "p1", "component": "regular"}])
        self.assertEqual(rows[0]["field_evidence"]["pay_date"]["value"], "2026-12-15")
        self.assertNotIn("record_date", rows[0]["field_evidence"])
