import hashlib
import json
import unittest
from pathlib import Path

from d2d.hashing import sha256_text_matches

ROOT = Path(__file__).resolve().parents[1]
PARENT = ROOT / "data/ca-gt-freezes/ca-gt-freeze-20261221-v3.3/announcement.json"
CANDIDATE = ROOT / "data/ca-announcement-groundtruth-v3.5-pending-adjudicated-01.json"
DECISIONS = ROOT / "reports/ca-gt-pending-review-20261223/decisions.json"
PARENT_SHA = "9d99f8e1d7f13c46dc59d9ae8460b0e0d3581208ba0766273354d893216c5cf3"
# 2026-12-24 SEC T+1 addendum: the two update references keep their stable IDs
# but move their announcement/index date to the SEC filing date (T+1).
SEC_T1_UPDATED = {
    "CA-special-cash-01-update-20250916": ("2025-09-17", "2025-09-16"),
    "CA-special-cash-11-update-20240826": ("2024-08-27", "2024-08-26"),
}


class PendingGTReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parent = json.loads(PARENT.read_text(encoding="utf-8"))
        cls.candidate = json.loads(CANDIDATE.read_text(encoding="utf-8"))
        cls.decisions = json.loads(DECISIONS.read_text(encoding="utf-8"))["decisions"]
        cls.refs = {r["reference_id"]: r for r in cls.candidate["references"]}

    def field(self, rid, key):
        return self.refs[rid]["same_day_fields"][key]

    def test_parent_frozen_gt_is_untouched_and_candidate_is_separate(self):
        self.assertTrue(sha256_text_matches(PARENT, PARENT_SHA))
        self.assertEqual(self.candidate["parent_gt_sha256"], PARENT_SHA)
        self.assertEqual(self.candidate["dataset_status"], "versioned_review_candidate")
        pointer = json.loads((ROOT / "data/ca-gt-frozen-current.json").read_text(encoding="utf-8"))
        self.assertEqual(pointer["freeze_id"], "ca-gt-freeze-20261221-v3.3")
        self.assertNotIn("v3.5", pointer["freeze_id"])

    def test_only_the_reviewed_references_changed(self):
        parent = {r["reference_id"]: r for r in self.parent["references"]}
        targets = set(self.decisions)
        self.assertEqual(len(targets), 15)
        for rid, ref in self.refs.items():
            if rid in targets or rid in SEC_T1_UPDATED:
                continue
            self.assertEqual(ref, parent[rid], rid)
        self.assertEqual(len(parent), len(self.refs))

    def test_sec_t1_index_dates_are_explicit(self):
        for rid, (announcement, release) in SEC_T1_UPDATED.items():
            ref = self.refs[rid]
            self.assertEqual(ref["announcement_date"], announcement)
            self.assertEqual(ref["issuer_release_date"], release)
            self.assertEqual(ref["sec_filing_date"], announcement)
            self.assertEqual(ref["index_date"], announcement)

    def test_resolved_fields_are_explicit(self):
        self.assertEqual(self.field("CA-legacy-bac-div-2026-12-04", "ex_date")["value"], "2026-12-04")
        self.assertEqual(self.field("CA-legacy-bac-div-2026-12-04", "ex_date")["status"], "DERIVED")
        self.assertEqual(self.refs["CA-legacy-bac-div-2026-12-04"]["missing_required_fields"], [])
        self.assertEqual(self.field("CA-buyback_or_tender-01-review02-20261102", "event_date")["value"], "2026-10-28")
        self.assertEqual(self.field("CA-buyback_or_tender-01-review02-20261102", "buyback_price")["status"], "NOT_DISCLOSED_AT_ANNOUNCEMENT")
        self.assertEqual(self.field("CA-buyback_or_tender-16-review02-20260226", "event_date")["value"], "2025-11-10")
        self.assertEqual(self.field("CA-buyback_or_tender-20-review02-20240502", "event_date")["value"], "2024-03-01")
        self.assertEqual(self.field("CA-buyback_or_tender-20-review02-20240502", "buyback_price")["value"], "62.09")
        self.assertEqual(self.field("CA-demerger_or_spin_off-02-review02-20261211", "ex_date")["value"], "2026-12-28")
        self.assertEqual(self.field("CA-demerger_or_spin_off-07-review02-20260513", "child_issuance")["value"], "119,273,833")
        self.assertEqual(self.field("CA-demerger_or_spin_off-07-review02-20260513", "ex_date")["value"], "2026-05-27")
        self.assertEqual(self.field("CA-demerger_or_spin_off-09-review02-20260605", "ex_date")["value"], "2026-06-15")
        self.assertEqual(self.field("CA-demerger-hon-solstice-2024-10-08-review02-20251001", "ex_date")["value"], "2025-10-20")
        self.assertEqual(self.field("CA-demerger-ge-vernova-2021-11-09-review02-20240229", "ex_date")["value"], "2024-03-27")

    def test_spinoff_not_disclosed_fields_are_not_defaulted(self):
        for rid in (
            "CA-demerger_or_spin_off-02-review02-20261211",
            "CA-demerger_or_spin_off-07-review02-20260513",
            "CA-demerger_or_spin_off-09-review02-20260605",
            "CA-demerger-hon-solstice-2024-10-08-review02-20251001",
            "CA-demerger-ge-healthcare-2021-11-09-review02-20221130",
            "CA-demerger-ge-vernova-2021-11-09-review02-20240229",
        ):
            self.assertEqual(self.field(rid, "child_ccy")["status"], "NOT_DISCLOSED_AT_ANNOUNCEMENT", rid)
            if rid.endswith("20260513"):
                self.assertEqual(self.field(rid, "child_issuance")["status"], "PRESENT")
            else:
                self.assertEqual(self.field(rid, "child_issuance")["status"], "NOT_DISCLOSED_AT_ANNOUNCEMENT", rid)
        self.assertEqual(
            self.field("CA-demerger-ge-healthcare-2021-11-09-review02-20221130", "ex_date")["status"],
            "NOT_DISCLOSED_AT_ANNOUNCEMENT",
        )

    def test_formula_branch_and_terminated_fields_stay_unresolved(self):
        tcbx = self.refs["CA-merger-06-review02-20260202"]
        self.assertEqual(self.field("CA-merger-06-review02-20260202", "target_identity")["value"], "Keystone Bancshares, Inc.")
        self.assertEqual(self.field("CA-merger-06-review02-20260202", "acquirer_identity")["value"], "Third Coast Bancshares, Inc.")
        self.assertEqual(self.field("CA-merger-06-review02-20260202", "cash_term")["status"], "UNRESOLVED")
        self.assertEqual(self.field("CA-merger-06-review02-20260202", "stock_term")["status"], "UNRESOLVED")
        self.assertEqual(self.field("CA-merger-06-review02-20260202", "event_dates")["value"],
                         {"announcement_date": "2025-10-22", "completion_date": "2026-02-01"})
        for rid in ("CA-rights-07-review02-20250227", "CA-rights-06-review02-20260911"):
            for key in ("subscription_price", "subscription_ratio", "currency", "ex_date", "issuer_identity"):
                self.assertEqual(self.field(rid, key)["status"], "UNRESOLVED", (rid, key))
            self.assertEqual(self.refs[rid]["gt_node_role"], "FOLLOWUP_TERMINATED_NOT_COMPLETE")
        self.assertEqual(self.field("CA-merger-06", "cash_term")["status"], "UNRESOLVED")
        self.assertEqual(self.field("CA-merger-14", "stock_term")["status"], "UNRESOLVED")

    def test_remaining_unresolved_required_fields_are_expected(self):
        unresolved = {
            rid: sorted(k for k, item in self.refs[rid]["same_day_fields"].items()
                        if item.get("status") == "UNRESOLVED")
            for rid in self.decisions
            if any(item.get("status") == "UNRESOLVED" for item in self.refs[rid]["same_day_fields"].values())
        }
        self.assertEqual(set(unresolved), {
            "CA-merger-06", "CA-merger-14", "CA-rights-07-review02-20250227",
            "CA-rights-06-review02-20260911", "CA-merger-06-review02-20260202",
        })
        self.assertEqual(self.candidate["pending_field_review"]["remaining_unresolved_required_fields"], 14)

    def test_field_sources_never_postdate_the_task(self):
        for rid in self.decisions:
            ref = self.refs[rid]
            for key, item in ref["same_day_fields"].items():
                if item.get("source_date"):
                    self.assertLessEqual(item["source_date"], ref["announcement_date"], (rid, key))


if __name__ == "__main__":
    unittest.main()
