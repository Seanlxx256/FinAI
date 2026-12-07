import unittest

from d2d.ca_revisions import apply, sort_records, validate_record


def event(**dates):
    return {"event_id": "evt", "family": "CASH_DIVIDEND",
            "dates": {"ex_date": "2026-11-12", "record_date": "2026-11-12",
                      "pay_date": "2026-11-16", **dates},
            "terms": {"amount_per_share": "0.27", "currency": "USD"}}


def amend(public, sequence, **changes):
    return {"event_id": "evt", "action": "AMEND", "public_date": public,
            "sequence": sequence, "dates": changes, "terms": {}}


class CaRevisionsTest(unittest.TestCase):
    def test_amend_preserves_before_after_and_invalidates_confirmation(self):
        records = sort_records([
            {"event_id": "evt", "action": "CONFIRM", "public_date": "2026-11-17",
             "sequence": 1, "role": "pay_date", "date": "2026-11-16"},
            amend("2026-11-20", 2, pay_date="2026-11-30"),
        ], "2026-11-21")
        result = apply(event(), records)
        self.assertEqual(result["dates"]["pay_date"], "2026-11-30")
        amend_version = next(v for v in result["versions"] if v["action"] == "AMEND")
        self.assertEqual(amend_version["before"], {
            "dates": {"pay_date": "2026-11-16"}, "terms": {}})
        # The earlier payment confirmation no longer matches the amended date.
        self.assertNotIn("pay_date", result["confirmed"])

    def test_confirm_matches_an_elapsed_scheduled_date(self):
        records = sort_records([
            {"event_id": "evt", "action": "CONFIRM", "public_date": "2026-11-17",
             "sequence": 1, "role": "pay_date", "date": "2026-11-16"},
        ], "2026-11-18")
        result = apply(event(), records)
        self.assertEqual(result["confirmed"], {"pay_date": "2026-11-16"})

    def test_confirm_rejects_forward_dated_or_wrong_role(self):
        for bad in (
            {"role": "pay_date", "date": "2026-11-30", "public_date": "2026-11-17"},
            {"role": "completion_date", "date": "2026-11-16", "public_date": "2026-11-17"},
            {"role": "pay_date", "date": "2026-11-10", "public_date": "2026-11-17"},
        ):
            with self.assertRaises(ValueError):
                apply(event(), [{"event_id": "evt", "action": "CONFIRM",
                                 "public_date": bad["public_date"], "sequence": 1,
                                 "role": bad["role"], "date": bad["date"]}])

    def test_cancel_marks_cancelled(self):
        result = apply(event(), [{"event_id": "evt", "action": "CANCEL",
                                  "public_date": "2026-11-21"}])
        self.assertTrue(result["cancelled"])

    def test_sort_records_orders_and_rejects_duplicate_conflicts(self):
        records = sort_records([
            amend("2026-11-20", 2, pay_date="2026-11-30"),
            amend("2026-11-19", 1, ex_date="2026-11-13"),
        ], "2026-11-21")
        self.assertEqual([r["sequence"] for r in records], [1, 2])
        with self.assertRaises(ValueError):
            sort_records([amend("2026-11-19", 1, ex_date="2026-11-13"),
                          amend("2026-11-19", 1, ex_date="2026-11-14")], "2026-11-21")

    def test_record_validation_requires_identity_and_dates(self):
        with self.assertRaises(ValueError):
            validate_record({"action": "AMEND", "public_date": "2026-11-19", "sequence": 1})
        with self.assertRaises(ValueError):
            validate_record({"event_id": "e", "action": "AMEND",
                             "public_date": "not-a-date", "sequence": 1})
        with self.assertRaises(ValueError):
            validate_record({"event_id": "e", "action": "AMEND",
                             "public_date": "2026-11-19"})


if __name__ == "__main__":
    unittest.main()
