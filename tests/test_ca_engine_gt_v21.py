import hashlib
import json
import unittest
from collections import Counter
from pathlib import Path

from d2d.ca_benchmark import build_pair_tasks, build_tasks

ROOT = Path(__file__).resolve().parents[1]
V2 = ROOT / "data/ca-engine-groundtruth-v2.json"
V21 = ROOT / "data/ca-engine-groundtruth-v2.1.json"
V21_SHA = ROOT / "data/ca-engine-groundtruth-v2.1.sha256"
CHAINS = ROOT / "data/ca-engine-groundtruth-v2-chains.json"


class EngineGroundTruthV21Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v2 = json.loads(V2.read_text(encoding="utf-8"))
        cls.d = json.loads(V21.read_text(encoding="utf-8"))
        cls.chain = json.loads(CHAINS.read_text(encoding="utf-8"))
        cls.refs = cls.d["references"]
        cls.by_id = {r["reference_id"]: r for r in cls.refs}

    def test_counts_and_unique_ids(self):
        self.assertEqual(self.d["root_reference_count"], 191)
        self.assertEqual(self.d["reference_count"], 200)
        self.assertEqual(len(self.refs), 200)
        self.assertEqual(len({r["reference_id"] for r in self.refs}), 200)
        self.assertEqual(self.d["chain_count"], 191)
        self.assertEqual(self.d["open_chain_count"], 68)
        self.assertEqual(self.d["complete_chain_count"], 103)
        self.assertEqual(self.d["not_applicable_chain_count"], 20)
        self.assertEqual(Counter(r["reference_id"] for r in self.refs).most_common(1)[0][1], 1)

    def test_roots_preserve_v2_event_fields(self):
        # GE and DIS legitimately have multiple events on one ticker/date, so
        # root order is the stable alignment key here.
        roots = [r for r in self.refs if r.get("sequence") == 1]
        self.assertEqual(len(roots), 191)
        for root, ref in zip(roots, self.v2["references"]):
            self.assertEqual(root["engine_fields"], ref["engine_fields"])
            self.assertEqual(root["source"], ref["source"])

    def test_duplicate_stock_split_ids_repaired(self):
        mfon = next(r for r in self.refs if r["ticker"] == "MFON"
                    and r["action_type"] == "STOCK_SPLIT_REVERSE")
        self.assertEqual(mfon["reference_id"], "CA-stock_split_reverse-11")
        self.assertEqual(mfon["chain_id"], "CA-stock_split_reverse-11")
        mfon_chain = next(c for c in self.d["chains"] if c["ticker"] == "MFON")
        self.assertEqual(mfon_chain["chain_id"], "CA-stock_split_reverse-11")
        self.assertEqual(mfon_chain["reference_ids"], ["CA-stock_split_reverse-11"])

    def test_later_date_nodes_are_independent(self):
        for rid in ("CA-demerger_or_spin_off-05-u1", "CA-merger-14-u1",
                    "CA-merger-03-u1", "CA-buyback_or_tender-07-later-20241031",
                    "CA-buyback_or_tender-12-later-20261105",
                    "CA-buyback_or_tender-18-later-20250515",
                    "CA-buyback_or_tender-09-later-20261102",
                    "CA-rights-01-later-20240306"):
            self.assertIn(rid, self.by_id)
            self.assertGreater(int(self.by_id[rid].get("sequence", 0)), 1)
        self.assertEqual(self.by_id["CA-merger-14-u1"]["announcement_date"], "2025-02-28")
        self.assertEqual(self.by_id["CA-merger-14-u1"]["engine_fields"]["stock_term"]["value"], "0.03552")

    def test_later_nodes_separate_same_day_and_cumulative_fields(self):
        csgp = self.by_id["CA-merger-14-u1"]
        self.assertEqual(set(csgp["same_day_fields"]), {"stock_term"})
        self.assertTrue({"stock_term", "cash_term", "receiving_security"} <= set(csgp["engine_fields"]))
        by = self.by_id["CA-merger-03-u1"]
        self.assertEqual(set(by["same_day_fields"]),
                         {"stock_term", "cash_term", "cash_ccy"})
        root = self.by_id["CA-merger-14"]
        self.assertEqual(root["same_day_fields"], root["engine_fields"])

    def test_tasks_include_later_dates(self):
        tasks = build_tasks(self.refs)
        self.assertEqual(len(tasks), 200)
        self.assertEqual(len({t.task_id for t in tasks}), 200)
        self.assertIn("SITC", {t.ticker for t in tasks})

    def test_pair_tasks_group_same_ticker_date(self):
        tasks = build_pair_tasks(self.refs)
        self.assertEqual(len(tasks), 198)
        self.assertEqual(len({t.task_id for t in tasks}), 198)
        ge = next(t for t in tasks if t.ticker == "GE" and t.announcement_date == "2021-11-09")
        dis = next(t for t in tasks if t.ticker == "DIS" and t.announcement_date == "2026-11-17")
        self.assertEqual(len(ge.reference_ids), 2)
        self.assertEqual(len(dis.reference_ids), 2)
        for task in tasks:
            self.assertNotIn("reference_ids", task.as_input())
            self.assertTrue(task.reference_ids)

    def test_no_gt_gap(self):
        self.assertFalse(self.d.get("gt_gap_status_allowed", False))
        for ref in self.refs:
            for item in ref.get("engine_fields", {}).values():
                self.assertNotEqual(item.get("status"), "GT_GAP")

    def test_content_hash(self):
        canonical = hashlib.sha256(
            json.dumps(self.refs, ensure_ascii=False, sort_keys=True,
                       separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        self.assertEqual(self.d["content_sha256"], canonical)
        self.assertEqual(V21_SHA.read_text(encoding="utf-8").split()[0], canonical)


if __name__ == "__main__":
    unittest.main()
