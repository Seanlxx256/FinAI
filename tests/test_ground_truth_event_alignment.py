import json
import unittest

from d2d.ai.references import prepare_reference_input, resolve_reference_output, rule_reference_reviews
from d2d.content.parse import parse_document
from d2d.ground_truth_db import connect, create_benchmark_task, freeze_release, import_events, score_benchmark
from d2d.model import SourceDocument, SourceType
from d2d.research_resolution import grounded_rows
from tools.ground_truth_migrate import bind_supplier_claims


def extract(html, published):
    url = "https://www.sec.gov/example.htm"
    parsed = parse_document(html.encode(), url=url, content_type="text/html", http_status=200)
    doc = SourceDocument("document", url, SourceType.REGULATOR, "", 200, True,
                         text=parsed["text"], published_at=published)
    prepared = prepare_reference_input(doc, None, parsed["tables"])
    reviews = rule_reference_reviews(prepared, published)
    return parsed, prepared, grounded_rows(reviews, parsed["text"])


def prediction(row, published):
    fields = {field: data["value"] for field, data in row["fields"].items()}
    dates = {key: fields.pop(key) for key in ("pay_date", "record_date")}
    for key in ("installment_number", "installment_count"):
        if key in fields:
            fields[key] = int(fields[key])
    dates["publication_date"] = published
    return {"security_id": "US:ZZZ:COMMON", "family": "CASH_DIVIDEND", "dates": dates,
            "component": row["component"], "terms": fields}


def reference(ident, dates, terms, *, component=None, group="Z"):
    return {"event_id": ident, "ticker": "ZZZ", "family": "CASH_DIVIDEND", "dates": dates,
            "terms": terms, "component": component, "declaration_id": group}


class GroundTruthEventAlignmentTest(unittest.TestCase):
    def setUp(self):
        self.db = connect(":memory:")

    def tearDown(self):
        self.db.close()

    def register(self, records, start="2025-01-01", end="2025-12-31"):
        import_events(self.db, records)
        create_benchmark_task(self.db, "t", "give_text", {
            "date_role": "publication_date", "start": start, "end": end,
        }, {})
        freeze_release(self.db, "t", 1, [{"event_id": r["event_id"], "version": 1} for r in records], [])

    def test_shared_payment_proof_retains_both_dividends_and_never_uses_total(self):
        disclosure = """<p>The Board authorized a $2.40 per share special cash dividend to be paid to
        shareholders of record at the close of business on January 15, 2026. The Board also authorized a
        $0.30 per share quarterly dividend to be paid to shareholders of record at the close of business
        on January 15, 2026. Both the $2.40 per share special cash dividend and the $0.30 per share
        quarterly dividend ($2.70 per share in total) are payable on January 30, 2026.</p>"""
        published = "2025-12-10"
        parsed, prepared, rows = extract(disclosure, published)
        self.assertEqual(len(rows), 2)
        self.assertEqual(len({tuple(row["declaration_span"]) for row in rows}), 1)
        events = [prediction(row, published) for row in rows]
        self.assertEqual({e["terms"]["amount"] for e in events}, {"0.30", "2.40"})
        self.assertTrue(all("currency" not in e["terms"] for e in events))
        for row in rows:
            self.assertIn("January 30, 2026", row["fields"]["pay_date"]["quote"])
        payload = {"schema_version": "ai-reference-1", "events":
                   [{"paragraph_id": row["source"]["paragraph_id"], "component": row["component"]} for row in rows]}
        valid, errors, selected = resolve_reference_output(json.dumps(payload), prepared.sources)
        self.assertTrue(valid)
        self.assertFalse(errors)
        self.assertEqual(grounded_rows(selected, parsed["text"]), rows)
        dates = {"announcement_date": published, "record_date": "2026-01-15", "payment_date": "2026-01-30"}
        self.register([reference("special", dates, {"amount_per_share": "2.40"}, component="special"),
                       reference("quarterly", dates, {"amount_per_share": "0.30"})])
        scores = score_benchmark(self.db, "t", 1, events[::-1])
        self.assertEqual((scores["matched_events"], scores["matched_declarations"], scores["field_accuracy"]), (2, 1, 1))
        duplicated = score_benchmark(self.db, "t", 1, [events[0], events[0]])
        self.assertEqual((duplicated["matched_events"], duplicated["missed_events"], duplicated["extra_events"]), (1, 1, 1))
        candidates = [reference("special", dates, {"amount_per_share": "2.40"}),
                      reference("quarterly", dates, {"amount_per_share": "0.30"})]
        gt = {"events": candidates, "supplier_claims": {"ZZZ": {
            "source": "vendor", "source_event_id": "one", "verdict": "REVIEW_REQUIRED",
            "fields": {"record_date": dates["record_date"], "pay_date": dates["payment_date"], "distribution_amount": "0.300"}}}}
        bind_supplier_claims(self.db, gt)
        claim = self.db.execute("SELECT event_id FROM claim_references").fetchone()
        self.assertEqual(claim["event_id"], "quarterly")
        gt["supplier_claims"]["ZZZ"]["fields"]["distribution_amount"] = "2.70"
        bind_supplier_claims(self.db, gt)
        self.assertIsNone(self.db.execute("SELECT event_id FROM claim_references").fetchone()["event_id"])
        _, _, blocked = extract(disclosure.replace("$2.70", "$8.00"), published)
        self.assertFalse(any("pay_date" in row["fields"] for row in blocked))
        _, _, conditional = extract(disclosure.replace("January 30, 2026.", "January 30, 2026, subject to approval."), published)
        self.assertFalse(any("pay_date" in row["fields"] for row in conditional))

    def test_one_declaration_two_table_installments_with_separate_date_rows(self):
        disclosure = """<p>The Board of Directors today declared a cash dividend of $2.60 per share.
        This represents a 5% increase over the $2.50 per share previously paid. The dividend will be paid
        in two installments of $1.30 per share, according to the following record and payable dates:</p>
        <table><tr><th>Record Dates</th><th>Payable Dates</th></tr>
        <tr><td>December 16, 2025</td><td>January 22, 2026</td></tr>
        <tr><td>June 11, 2026</td><td>July 13, 2026</td></tr>
        </table>"""
        published = "2025-11-17"
        _, _, rows = extract(disclosure, published)
        self.assertEqual(len(rows), 2)
        self.assertEqual(len({tuple(row["declaration_span"]) for row in rows}), 1)
        events = [prediction(row, published) for row in rows]
        self.register([reference("payment-1", {"announcement_date": published, "record_date": "2025-12-16",
                                              "payment_date": "2026-01-22"},
                                 {"amount_per_share": "1.3", "installment_number": 1, "installment_count": 2}),
                       reference("payment-2", {"announcement_date": published, "record_date": "2026-06-11",
                                              "payment_date": "2026-07-13"},
                                 {"amount_per_share": "1.3", "installment_number": 2, "installment_count": 2})])
        scores = score_benchmark(self.db, "t", 1, events[::-1])
        self.assertEqual((scores["matched_events"], scores["matched_declarations"], scores["field_accuracy"]), (2, 1, 1))
        incomplete = score_benchmark(self.db, "t", 1, events[:1])
        self.assertEqual(incomplete["missed_event_ids"], ["payment-2"])
        for bad in [disclosure.replace("$1.30", "$1.50"), disclosure.replace("Payable Dates", "Schedule"),
                    disclosure.replace("<td>July 13, 2026</td>", "<td>July 13, 2026 (*)</td>")
                              .replace("<td>June 11, 2026</td>", "<td colspan='2'>June 11, 2026</td>")]:
            with self.subTest(bad=bad):
                self.assertFalse(extract(bad, published)[2])

    def test_post_split_rate_uses_publication_and_retains_source_basis(self):
        html = """<p>The Board approved a two-for-one stock split. The additional shares will be distributed
        on September 2, 2025.</p><p>The Board of Directors approved the third quarter 2025 dividend on its
        Common Stock in the amount of $0.24 per share (or $0.12 per share post-split) to be paid on
        October 14, 2025 to shareholders of record as of September 22, 2025.</p>"""
        approved, published = "2025-08-05", "2025-08-06"
        _, _, rows = extract(html, published)
        self.assertEqual(len(rows), 1)
        item = prediction(rows[0], published)
        self.assertEqual(item["terms"]["amount"], "0.12")
        self.assertEqual(item["terms"]["pre_split_amount_per_share"], "0.24")
        self.assertEqual(item["terms"]["cadence"], "quarterly")
        self.assertEqual(item["component"], "unknown")
        dates = {"board_approval_date": approved, "announcement_date": published,
                 "record_date": "2025-09-22", "payment_date": "2025-10-14"}
        item["dates"]["board_approval_date"] = approved
        self.register([reference("correct-publication", dates, {"amount_per_share": "0.12", "amount_basis": "post_split"}),
                       reference("out-of-window", dates | {"announcement_date": approved}, {"amount_per_share": "0.24"})],
                      start=published, end=published)
        score = score_benchmark(self.db, "t", 1, [item])
        self.assertEqual((score["reference_events"], score["matched_events"], score["field_accuracy"]), (1, 1, 1))
        wrong_day = item | {"dates": item["dates"] | {"publication_date": approved}}
        self.assertEqual(score_benchmark(self.db, "t", 1, [wrong_day])["matched_events"], 0)
        self.assertFalse(extract(html.replace("September 2, 2025", "September 28, 2025"), published)[2])
