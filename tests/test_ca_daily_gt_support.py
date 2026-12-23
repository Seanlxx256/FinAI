import hashlib
import json
import unittest
from pathlib import Path

from d2d.content.parse import parse_document

ROOT = Path(__file__).resolve().parents[1]
ANNOUNCEMENT = ROOT / "data/ca-announcement-groundtruth-v3.4-daily-support-01.json"
LIFECYCLE = ROOT / "data/ca-lifecycle-groundtruth-v1.4-daily-support-01.json"
EVIDENCE = ROOT / "outputs/daily-gt-review-20261223/review-evidence.json"
POINTER = ROOT / "data/ca-gt-frozen-current.json"
NEW_EVENTS = {
    "CA-special-cash-18", "CA-special-cash-20", "CA-special-cash-06",
    "CA-special-cash-13", "CA-special-cash-19", "CA-stock-dividend-18",
}


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


class DailyGTSupportCandidateTests(unittest.TestCase):
    def test_candidate_promotes_six_without_changing_the_default_pointer(self):
        life = read(LIFECYCLE)
        ann = read(ANNOUNCEMENT)
        reviewed = {e["event_key"] for e in life["events"] if e.get("review_status") == "source_reviewed"}
        self.assertEqual(len(reviewed), 9)
        self.assertTrue(NEW_EVENTS <= reviewed)
        self.assertEqual(ann["source_reviewed_count"], 20)
        self.assertEqual(ann["reference_count"], 230)
        self.assertEqual(len(life["events"]), 56)
        self.assertEqual(read(POINTER)["freeze_id"], "ca-gt-freeze-20261221-v3.3")
        self.assertEqual(ann["daily_support_supplement"]["status"], "review_candidate_not_frozen")

    def test_promoted_events_have_complete_lifecycle_shape(self):
        life = read(LIFECYCLE)
        for event in life["events"]:
            if event["event_key"] not in NEW_EVENTS:
                continue
            self.assertEqual(event["review_status"], "source_reviewed")
            self.assertTrue(event["business_key"])
            self.assertTrue(event["final_required_fields"])
            self.assertEqual(len(event["announcement_reference_ids"]), 2)
            self.assertEqual(event["initial_missing_required"], ["ex_date"])
            for follow in event["followup_disclosures"]:
                self.assertTrue(all(not isinstance(v, dict) for v in follow["fields"].values()))

    def test_promoted_initial_nodes_are_source_reviewed(self):
        ann = read(ANNOUNCEMENT)
        refs = {r["reference_id"]: r for r in ann["references"]}
        for event in read(EVIDENCE)["events"]:
            ref = refs[event["initial_reference_id"]]
            self.assertEqual(ref["review_status"], "source_reviewed")
            self.assertEqual(ref["missing_required_fields"], ["ex_date"])
            self.assertEqual(ref["engine_fields"]["ex_date"]["status"], "NOT_DISCLOSED_AT_ANNOUNCEMENT")
            self.assertIn("gt_review", ref)
            self.assertTrue(ref["gt_review"]["business_key_evidence"])

    def test_all_evidence_quotes_exist_in_saved_official_sources(self):
        evidence = read(EVIDENCE)
        source_docs = {}
        for doc in evidence["source_documents"]:
            source_docs[(doc["ticker"], "business_key" if "10q" in doc["url"] else "initial")] = ROOT / doc["file"]
        for event in evidence["events"]:
            ticker = event["ticker"]
            initial = parse_document(source_docs[(ticker, "initial")].read_bytes(),
                                     content_type="text/html", http_status=200).get("text", "")
            for field in event["initial_required_fields"].values():
                quote = field.get("quote")
                if quote:
                    self.assertIn(quote, initial, f"{ticker}: {quote}")
            for item in event["business_key_evidence"]:
                source = "business_key" if "10q" in item["source_url"] else "initial"
                text = initial if source == "initial" else parse_document(
                    source_docs[(ticker, "business_key")].read_bytes(),
                    content_type="text/html", http_status=200,
                ).get("text", "")
                self.assertIn(item["quote"], text, f"{ticker}: {item}")

    def test_evidence_file_hashes_match_candidate_sources(self):
        evidence = read(EVIDENCE)
        for doc in evidence["source_documents"]:
            path = ROOT / doc["file"]
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), doc["sha256"])


if __name__ == "__main__":
    unittest.main()
