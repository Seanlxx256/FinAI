import unittest
import tempfile
from pathlib import Path

from d2d.ai.shadow import detect_gap
from d2d.extract import extract_dividend_fields, extract_dividend_table
from d2d.model import Reason, Security, Status
from d2d.us_event import competing_dividends
from d2d.verify import verify
from d2d.textutil import html_to_text
from test_ai_shadow import DOC_TEXT, make_claim, make_doc


class CompetingDividendTest(unittest.TestCase):
    def test_table_fields_are_bound_to_their_own_cells(self):
        header = ('<th>Notes</th><th>Record Date</th><th>Pay Date</th>'
                  '<th>Dividend Per Share</th><th>Total Amount</th>')
        dates = '<td>November 10, 2026</td><td>November 12, 2026</td><td>November 16, 2026</td>'
        for value in ('', 'C$0.27'):
            with self.subTest(value=value):
                raw = f'<table><tr>{header}</tr><tr>{dates}<td>{value}</td><td>$27.50</td></tr></table>'
                claim = make_claim()
                doc = make_doc(html_to_text(raw))
                extracted = extract_dividend_table(raw, doc.text, claim.fields)
                if not value:
                    self.assertEqual(extracted, [])
                    continue
                fields = {e.field_name: e.value for e in extracted}
                self.assertEqual(fields['record_date'], claim.fields['record_date'])
                self.assertEqual(fields['pay_date'], claim.fields['pay_date'])
                self.assertEqual(fields['currency'], 'CAD')
                self.assertEqual(fields['distribution_amount'], claim.fields['distribution_amount'])
                result = verify(claim, Security(ticker='AAPL', resolved=True), [doc], [(doc, extracted)])
                self.assertEqual(result['status'], Status.BLOCKED)

    def test_formal_table_diagnostic_triggers_shadow_for_a_plain_table(self):
        doc = make_doc('Record Date Payment Date 2026-11-12 2026-11-16 0.27 0.30')
        gap = detect_gap([doc], [], {}, priority_ids={doc.doc_id})
        self.assertTrue(gap['trigger'])
        self.assertIn('verifier_event_ambiguity', gap['reasons'])
        self.assertEqual(gap['candidate_doc_ids'], [doc.doc_id])

    def test_sec_split_currency_cells_use_only_adjacent_symbol(self):
        raw = ('<table><tr><th>Record Date</th><th>Pay Date</th><th></th>'
               '<th>Dividend Per Share</th><th></th><th>Total Amount</th></tr>'
               '<tr><td>November 12, 2026</td><td>November 16, 2026</td><td>C$</td>'
               '<td>0.27</td><td>$</td><td>27.50</td></tr></table>')
        fields = {e.field_name: e.value for e in extract_dividend_table(raw, html_to_text(raw), make_claim().fields)}
        self.assertEqual(fields['distribution_amount'], make_claim().fields['distribution_amount'])
        self.assertEqual(fields['currency'], 'CAD')

    def test_verified_sample_can_trigger_review_with_complete_fields(self):
        doc = make_doc()
        fields = extract_dividend_fields(DOC_TEXT)
        gap = detect_gap([doc], [(doc, fields)], make_claim().fields, audit_sample=True)
        self.assertEqual(gap['missing_fields'], [])
        self.assertIn('verified_audit_sample', gap['reasons'])

    def test_tied_table_rows_cannot_be_selected_by_claimed_amount(self):
        table = ("<table><tr><th>Record Date</th><th>Payment Date</th>"
                 "<th>Dividend Per Share</th><th>Type</th></tr>"
                 "<tr><td>November 12, 2026</td><td>November 16, 2026</td><td>$0.27</td><td>Regular</td></tr>"
                 "<tr><td>November 12, 2026</td><td>November 16, 2026</td><td>$0.30</td><td>Special</td></tr></table>")
        html = f"<p>{DOC_TEXT}</p>{table}"
        text = html_to_text(html)
        claim = make_claim()
        rows = []
        self.assertEqual(extract_dividend_table(html, text, claim.fields, competing_rows=rows), [])
        self.assertEqual([row["amount"] for row in rows], ["0.27", "0.30"])
        for row in rows:
            self.assertEqual(row["dates"], {"record_date": "2026-11-12", "pay_date": "2026-11-16"})
            start, end = row["span"]
            self.assertEqual(text[start:end], row["quote"])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "announcement.body"
            path.write_text(html)
            doc = make_doc(text)
            doc.snapshot_path = str(path)
            result = verify(claim, Security(ticker="AAPL", resolved=True), [doc],
                            [(doc, extract_dividend_fields(DOC_TEXT))])
        self.assertEqual(result["status"], Status.BLOCKED)
        self.assertIn(Reason.MULTIPLE_DIVIDEND_CANDIDATES, result["reasons"])

    def test_complete_but_wrong_claim_cannot_resolve_shared_dates(self):
        for label in ("special", "supplemental"):
            with self.subTest(component=label):
                text = DOC_TEXT.replace(
                    "dividend of $0.27 per share of the Company's common stock.",
                    f"dividend of $0.27 per share and a {label} dividend of $0.30 per share.")
                doc = make_doc(text)
                # Simulate a parser that picked the first amount, then reported
                # complete coverage. The claim also names that amount.
                fields = extract_dividend_fields(DOC_TEXT)
                claim = make_claim()
                security = Security(ticker="AAPL", name="Apple Inc.", resolved=True)
                self.assertEqual(verify(claim, security, [make_doc()], [(make_doc(), fields)])["status"], Status.VERIFIED)
                result = verify(claim, security, [doc], [(doc, fields)])
                self.assertEqual(result["status"], Status.BLOCKED)
                self.assertIn(Reason.MULTIPLE_DIVIDEND_CANDIDATES, result["reasons"])
                rates = result["diagnostics"]["competing_dividend_candidates"][0]["candidates"]
                self.assertEqual([r["amount"] for r in rates], ["0.27", "0.30"])
                for rate in rates:
                    lo, hi = rate["span"]
                    self.assertEqual(text[lo:hi], rate["quote"])

    def test_same_amount_for_two_share_classes_still_is_competing(self):
        text = ("The board declared a dividend on Class A shares of $0.27 per share "
                "and a dividend on Class B shares of $0.27 per share, both payable on November 16, 2026.")
        rates = competing_dividends(text)
        self.assertEqual([r["share_class"] for r in rates], ["class a", "class b"])

    def test_previous_quarter_comparison_is_not_a_second_declaration(self):
        text = DOC_TEXT + " Last quarter the board declared a dividend of $0.24 per share."
        self.assertEqual(competing_dividends(text), [])
        text = ("The Company approved the fiscal 2027 annual dividend of $0.99 per share, "
                "an increase over the fiscal 2026 annual dividend of $0.94 per share.")
        self.assertEqual(competing_dividends(text), [])

    def test_shadow_prioritizes_ambiguous_document_despite_complete_fields(self):
        plain = make_doc()
        text = DOC_TEXT + " The board also declared a special dividend of $0.30 per share."
        ambiguous = make_doc(text, doc_id="ambiguous")
        fields = extract_dividend_fields(DOC_TEXT)
        gap = detect_gap([plain, ambiguous], [(plain, fields)], make_claim().fields)
        self.assertEqual(gap["missing_fields"], [])
        self.assertIn("competing_dividend_candidates", gap["reasons"])
        self.assertEqual(gap["candidate_doc_ids"][0], ambiguous.doc_id)
