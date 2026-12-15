import unittest
from tools.ca_daily_watch import classify_dividend_text, group_candidates
from d2d.sources.q4 import dividend_fields


class DailyWatchTests(unittest.TestCase):
    def test_q4_amount_with_parentheses(self):
        body = "declared a quarterly dividend of sixty-three cents ($0.63) per share on common stock. The record date is October 2, 2026 and payable November 2, 2026."
        f = dividend_fields(body)
        self.assertEqual(f.get("distribution_amount"), "0.63")
        self.assertEqual(f.get("record_date"), "2026-10-02")
        self.assertEqual(f.get("pay_date"), "2026-11-02")

    def test_classify_dividend_text(self):
        text = "The Board declared a quarterly dividend of $0.95 per share, payable February 10, 2027 to holders of record January 8, 2027."
        f = classify_dividend_text(text, "2026-10-27")
        self.assertEqual(f["distribution_amount"], "0.95")
        self.assertEqual(f["payment_date"], "2027-02-10")
        self.assertEqual(f["announcement_date"], "2026-10-27")

    def test_group_candidates_clusters_same_family(self):
        items = [
            {"family": "STOCK_SPLIT", "date": "2026-06-03", "doc":{"url":"a"}},
            {"family": "STOCK_SPLIT", "date": "2026-06-04", "doc":{"url":"b"}},
            {"family": "CASH_DIVIDEND", "date": "2026-06-03", "doc":{"url":"c"}},
        ]
        events = group_candidates(items)
        ev = {e["family"]: e for e in events}
        self.assertEqual(ev["STOCK_SPLIT"]["anchor"], "2026-06-03")
        self.assertEqual(len(ev["STOCK_SPLIT"]["candidates"]), 2)
        self.assertEqual(len(ev["CASH_DIVIDEND"]["candidates"]), 1)


if __name__ == "__main__":
    unittest.main()


class CompletionUpdateTests(unittest.TestCase):
    def test_201_completion_updates_existing_event(self):
        import tempfile
        from pathlib import Path
        from d2d import ledger as L
        from tools.ca_daily_watch import process_completions
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            conn = L.connect(root / "ledger.sqlite")
            L.run_start(conn, "r1")
            docs = [{"url": "https://www.sec.gov/a.htm", "form": "8-K", "filed": "2022-01-18", "text": "merger agreement", "items": "1.01"}]
            dbu = L.save_documents(conn, root / "blobs", docs)
            L.record_event(conn, "r1", "MSFT|2022-01-18", "MSFT", "MERGER", "2022-01-18", "discovered",
                           {"target": "Activision Blizzard", "announcement_date": "2022-01-18"},
                           [{"field": "target", "value": "Activision Blizzard", "url": docs[0]["url"], "filed": "2022-01-18", "form": "8-K", "extractor": "rule"}],
                           docs_by_url=dbu, model_used="rules")
            comp = {"url": "https://www.sec.gov/b.htm", "form": "8-K", "filed": "2023-10-13",
                    "text": "Completed the acquisition of Activision Blizzard.", "items": "2.01"}
            out = {"ticker": "MSFT", "events": [], "notes": []}
            process_completions(conn, "MSFT", [comp], {}, "r2", out, root / "blobs")
            self.assertEqual(len(out["events"]), 1)
            self.assertTrue(out["events"][0]["completion_update"])
            self.assertEqual(out["events"][0]["family"], "MERGER")
            self.assertEqual(out["events"][0]["fields"].get("completion_date"), "2023-10-13")
            self.assertEqual(out["events"][0]["fields"].get("target"), "Activision Blizzard")
            self.assertEqual(out["events"][0]["version"], 2)
            conn.close()


if __name__ == "__main__":
    unittest.main()


class IncrementalDigestTests(unittest.TestCase):
    def test_merge_seen_bounded(self):
        from tools.ca_daily_watch import merge_seen
        self.assertEqual(merge_seen(["a", "b"], ["b", "c"]), ["a", "b", "c"])
        self.assertEqual(merge_seen(["a", "b", "c"], ["d"], limit=2), ["c", "d"])

    def test_digest_markdown_and_payload(self):
        from tools.ca_daily_watch import build_digest, digest_markdown
        import datetime as dt
        results = [{"ticker": "AXP", "documents": 1, "notes": [], "events": [
            {"event_key": "AXP|2026-12-03", "family": "CASH_DIVIDEND", "anchor": "2026-12-03",
             "fields": {"amount_per_share": 0.95}, "sources": ["issuer_q4"], "changes": [{"change_type": "event.created"}]}],
            "incremental": {"skipped_sec": 2, "skipped_q4": 1, "prev_as_of": "2026-09-29"},
            "checkpoint": {"as_of": "2026-12-05", "sec_seen": 2, "q4_seen": 3}}]
        d = build_digest(results, "watch-test", dt.date(2026, 12, 5), 7, "/tmp/l.sqlite")
        self.assertEqual(len(d["events"]), 1)
        self.assertEqual(d["skipped"], {"sec": 2, "q4": 1})
        md = digest_markdown(d)
        self.assertIn("AXP|2026-12-03", md)
        self.assertIn("skipped seen docs (SEC/Q4): 2/1", md)
