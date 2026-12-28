import hashlib
import json
import unittest
from pathlib import Path

from d2d.ca_benchmark import build_tasks

ROOT = Path(__file__).resolve().parents[1]
CHAINS = ROOT / "data" / "ca-engine-groundtruth-v2-chains.json"
QUEUE = ROOT / "data" / "ca-engine-groundtruth-v2-chain-queue.json"
SHA = ROOT / "data" / "ca-engine-groundtruth-v2-chains.sha256"


class EventChainTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(CHAINS.read_text(encoding="utf-8"))
        cls.queue = json.loads(QUEUE.read_text(encoding="utf-8"))
        cls.refs = cls.data["references"]

    def test_chain_counts(self):
        self.assertEqual(self.data["chain_count"], 191)
        self.assertEqual(self.data["reference_count"], 200)
        self.assertEqual(self.data["open_chain_count"], 68)
        self.assertEqual(self.data["complete_chain_count"], 103)
        self.assertEqual(self.data["not_applicable_chain_count"], 20)
        self.assertEqual(len(self.queue["open_chains"]), 68)

    def test_sitc_update_is_independent_and_cumulative(self):
        root = next(ref for ref in self.refs if ref["reference_id"] == "CA-demerger_or_spin_off-05")
        update = next(ref for ref in self.refs if ref["reference_id"] == "CA-demerger_or_spin_off-05-u1")
        self.assertEqual(root["announcement_date"], "2024-07-30")
        self.assertEqual(update["announcement_date"], "2024-10-02")
        self.assertEqual(update["ticker"], root["ticker"])
        self.assertEqual(update["action_type"], root["action_type"])
        self.assertEqual(update["engine_fields"]["stock_rate"]["status"], "PRESENT")
        self.assertEqual(update["engine_fields"]["ex_date"]["status"], "PRESENT")
        self.assertEqual(update["engine_fields"]["child_ticker"]["status"], "PRESENT")
        self.assertEqual(update["field_updates"].keys(), {"stock_rate", "ex_date"})
        self.assertEqual(update["missing_required_fields"],
                         ["child_ccy", "child_issuance"])
        self.assertEqual(update["sequence"], 2)
        self.assertEqual(update["root_reference_id"], root["reference_id"])

    def test_tasks_are_independent_for_root_and_update(self):
        tasks = build_tasks(self.refs)
        self.assertEqual(len(tasks), 200)
        root_task = next(t for t, r in zip(tasks, self.refs)
                         if r["reference_id"] == "CA-demerger_or_spin_off-05")
        update_task = next(t for t, r in zip(tasks, self.refs)
                           if r["reference_id"] == "CA-demerger_or_spin_off-05-u1")
        self.assertEqual(root_task.task_id != update_task.task_id, True)
        self.assertEqual(update_task.ticker, "SITC")
        self.assertEqual(update_task.announcement_date, "2024-10-02")

    def test_queue_contains_open_sitc(self):
        chain = next(row for row in self.queue["open_chains"] if row["ticker"] == "SITC")
        self.assertEqual(chain["missing_required_fields"], ["child_ccy", "child_issuance"])
        self.assertEqual(chain["search_status"], "needs_later_official_document_search")

    def test_csgp_chain_completed_by_later_filing(self):
        chain = next(row for row in self.data["chains"] if row["ticker"] == "CSGP")
        self.assertEqual(chain["status"], "complete")
        self.assertEqual(chain["latest_missing_required_fields"], [])
        self.assertEqual(chain["updates"][0]["field_updates"], ["stock_term"])
        update = next(ref for ref in self.refs
                      if ref["reference_id"] == "CA-merger-14-u1")
        self.assertEqual(update["engine_fields"]["stock_term"]["value"], "0.03552")
        self.assertEqual(update["source"]["form"], "8-K")

    def test_by_chain_completed_and_conditional_cash_na(self):
        chain = next(row for row in self.data["chains"] if row["ticker"] == "BY")
        self.assertEqual(chain["status"], "complete")
        self.assertEqual(chain["latest_missing_required_fields"], [])
        update = next(ref for ref in self.refs
                      if ref["reference_id"] == "CA-merger-03-u1")
        self.assertEqual(update["engine_fields"]["stock_term"]["value"], "2.3539")
        self.assertEqual(update["engine_fields"]["cash_term"]["status"], "NOT_APPLICABLE")
        self.assertEqual(update["announcement_date"], "2025-04-01")

    def test_content_sha_matches_sidecar(self):
        canonical = hashlib.sha256(
            json.dumps(self.refs, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        self.assertEqual(self.data["content_sha256"], canonical)
        self.assertEqual(SHA.read_text(encoding="utf-8").split()[0], canonical)


if __name__ == "__main__":
    unittest.main()
