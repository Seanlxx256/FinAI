import hashlib
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V1 = ROOT / "data/ca-all-groundtruth-20261215.json"
V2 = ROOT / "data/ca-engine-groundtruth-v2.json"
V2_SHA = ROOT / "data/ca-engine-groundtruth-v2.sha256"


class EngineGroundTruthV2Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v1 = json.loads(V1.read_text(encoding="utf-8"))
        cls.v2 = json.loads(V2.read_text(encoding="utf-8"))
        cls.refs = cls.v2["references"]

    def test_reference_count_and_source(self):
        self.assertEqual(self.v2["reference_count"], 191)
        self.assertEqual(self.v2["source_reference_count"], 191)
        self.assertEqual(self.v2["source_dataset_sha256"], self.v1["content_sha256"])
        self.assertEqual(len(self.refs), 191)
        self.assertEqual(self.v2["dataset_status"], "frozen")

    def test_no_gt_gap_and_allowed_statuses(self):
        allowed = set(self.v2["status_enum"])
        observed = set()
        for ref in self.refs:
            for name, item in ref["engine_fields"].items():
                observed.add(item["status"])
                self.assertIn(item["status"], allowed)
                self.assertNotEqual(item["status"], "GT_GAP")
        self.assertFalse(self.v2["gt_gap_status_allowed"])
        self.assertNotIn("GT_GAP", observed)
        self.assertEqual(observed, {"PRESENT", "NOT_DISCLOSED_AT_ANNOUNCEMENT",
                                    "DERIVED", "NOT_APPLICABLE"})

    def test_us_schema_has_no_franking(self):
        for ref in self.refs:
            self.assertNotIn("franking", ref["engine_fields"])

    def test_every_required_field_is_present(self):
        from d2d.ca_engine_spec import required_fields
        for ref in self.refs:
            # The v2 GT predates the operational 229 candidate contract: its
            # DELISTING / TRADING_SUSPENSION references are D-only (empty
            # required), while the active candidate GT scores
            # delisting_effective_date and the four suspension fields.
            if ref["action_type"] in {"DELISTING", "TRADING_SUSPENSION"}:
                self.assertEqual(tuple(ref["engine_required_fields"]), ())
                continue
            required = required_fields(ref["action_type"])
            self.assertEqual(tuple(ref["engine_required_fields"]), required)
            self.assertEqual(set(ref["engine_fields"]), set(required))
            self.assertEqual(ref["missing_required_fields"], [])

    def test_regular_dividend_ex_date_derivation(self):
        regular = [ref for ref in self.refs
                   if ref["action_type"] == "REGULAR_CASH_DIVIDEND"]
        self.assertEqual(len(regular), 41)
        derived = [ref for ref in regular if ref["engine_fields"]["ex_date"]["status"] == "DERIVED"]
        self.assertEqual(len(derived), 40)
        for ref in derived:
            self.assertIn("US T+1", ref["engine_fields"]["ex_date"]["derivation_basis"])

    def test_content_sha_matches_sidecar(self):
        canonical = hashlib.sha256(
            json.dumps(self.v2["references"], ensure_ascii=False, sort_keys=True,
                       separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        self.assertEqual(self.v2["content_sha256"], canonical)
        self.assertEqual(V2_SHA.read_text(encoding="utf-8").split()[0], canonical)


if __name__ == "__main__":
    unittest.main()
