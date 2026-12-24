import unittest

from tools.publish_ca11_snapshot import build_review_queue


class SearchReviewQueueTests(unittest.TestCase):
    def test_only_c_and_low_confidence_enter_human_queue(self):
        evaluation = {
            "rows": [
                {"reference_id": "CA-c", "completeness_group": "C", "event_found": True},
                {"reference_id": "CA-c2", "completeness_group": "C", "event_found": False},
                {"reference_id": "CA-low", "completeness_group": "B", "event_found": True},
                {"reference_id": "CA-flag", "completeness_group": "B", "event_found": True},
                {"reference_id": "CA-signoff", "completeness_group": "A", "event_found": True},
            ]
        }
        references = {
            "CA-c": {"reference_id": "CA-c", "ticker": "AAA", "announcement_date": "2025-01-01",
                     "pending_field_review": {"outcome": "FIELDS_ADJUDICATED"},
                     "source": {"url": "https://www.sec.gov/a"}},
            "CA-c2": {"reference_id": "CA-c2", "ticker": "BBB", "announcement_date": "2025-01-02"},
            "CA-low": {"reference_id": "CA-low", "ticker": "CCC", "announcement_date": "2025-01-03"},
            "CA-flag": {"reference_id": "CA-flag", "ticker": "DDD", "announcement_date": "2025-01-04"},
            "CA-signoff": {"reference_id": "CA-signoff", "ticker": "EEE", "announcement_date": "2025-01-05"},
        }
        task_ids = {key: f"task-{key}" for key in references}
        predictions = {
            "task-CA-c": [{"confidence": {"level": "HIGH"}, "case_state": "awaiting_event_signoff"}],
            "task-CA-c2": [],
            "task-CA-low": [{"confidence": {"level": "LOW"}, "case_state": "human_review_required"}],
            "task-CA-flag": [{"confidence": {"level": "MEDIUM"}, "case_state": "human_review_required"}],
            "task-CA-signoff": [{"confidence": {"level": "HIGH"}, "case_state": "awaiting_event_signoff"}],
        }
        queue = build_review_queue(evaluation, references, task_ids, predictions)
        self.assertEqual([item["reference_id"] for item in queue], ["CA-c", "CA-low", "CA-c2"])
        by_id = {item["reference_id"]: item for item in queue}
        self.assertIn("completeness_C", by_id["CA-c"]["review_reasons"])
        self.assertTrue(by_id["CA-c"]["gt_pending"])
        self.assertIn("low_confidence", by_id["CA-low"]["review_reasons"])
        self.assertNotIn("CA-flag", by_id)
        self.assertNotIn("CA-signoff", by_id)


if __name__ == "__main__":
    unittest.main()
