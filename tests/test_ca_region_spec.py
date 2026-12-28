import unittest

from d2d.ca_engine_spec import ENGINE_REQUIRED_FIELDS, required_fields
from d2d.ca_region_spec import (
    FRANKING_ACTIONS,
    FRANKING_FIELD,
    FRANKING_SCHEMA,
    REGION_REQUIRED_FIELDS,
    SUPPORTED_REGIONS,
    field_schema_for_region,
    is_field_required,
    required_fields_by_region,
    required_fields_for_region,
)


class CARegionSpecTests(unittest.TestCase):
    def test_us_base_contract_unchanged(self):
        self.assertEqual(REGION_REQUIRED_FIELDS["US"], ENGINE_REQUIRED_FIELDS)
        for action, fields in ENGINE_REQUIRED_FIELDS.items():
            self.assertEqual(required_fields_for_region(action, "US"), tuple(fields))
            self.assertNotIn(FRANKING_FIELD, fields)
            self.assertFalse(is_field_required(action, FRANKING_FIELD, "US"))

    def test_au_franking_required_for_dividends_and_roc_only(self):
        self.assertEqual(
            FRANKING_ACTIONS,
            {"REGULAR_CASH_DIVIDEND", "SPECIAL_CASH_DIVIDEND", "RETURN_OF_CAPITAL"},
        )
        for action in FRANKING_ACTIONS:
            au = required_fields_for_region(action, "AU")
            self.assertIn(FRANKING_FIELD, au)
            self.assertEqual(au[:-1], tuple(ENGINE_REQUIRED_FIELDS[action]))
            self.assertTrue(is_field_required(action, FRANKING_FIELD, "AU"))
        for action in set(ENGINE_REQUIRED_FIELDS) - FRANKING_ACTIONS:
            self.assertNotIn(FRANKING_FIELD, required_fields_for_region(action, "AU"))

    def test_other_regions_do_not_require_franking(self):
        for region in ("CA", "HK"):
            for action in ENGINE_REQUIRED_FIELDS:
                self.assertFalse(is_field_required(action, FRANKING_FIELD, region))

    def test_unknown_region_is_rejected(self):
        with self.assertRaises(ValueError):
            required_fields_for_region("REGULAR_CASH_DIVIDEND", "ZZ")
        with self.assertRaises(ValueError):
            field_schema_for_region("ZZ")

    def test_franking_schema_and_components(self):
        self.assertEqual(set(FRANKING_SCHEMA["applicable_regions"]), {"AU"})
        self.assertEqual(set(FRANKING_SCHEMA["required_actions"]), set(FRANKING_ACTIONS))
        self.assertEqual(set(FRANKING_SCHEMA["components"]),
                         {"franking_status", "franking_percent",
                          "franking_credit_per_share", "franking_currency"})
        self.assertIn(FRANKING_FIELD, field_schema_for_region("AU"))
        self.assertEqual(field_schema_for_region("US"), {})
        self.assertEqual(set(required_fields_by_region()), set(SUPPORTED_REGIONS))

    def test_engine_spec_required_fields_is_region_aware(self):
        self.assertNotIn(FRANKING_FIELD, required_fields("REGULAR_CASH_DIVIDEND"))
        self.assertIn(FRANKING_FIELD, required_fields("REGULAR_CASH_DIVIDEND", "AU"))
        self.assertNotIn(FRANKING_FIELD, required_fields("STOCK_SPLIT_REVERSE", "AU"))

    def test_au_reference_schema_includes_franking(self):
        from d2d.ca_engine_benchmark import validate_reference_required_fields
        req = required_fields_for_region("REGULAR_CASH_DIVIDEND", "AU")
        fields = {k: {"status": "PRESENT", "value": "x"} for k in req}
        ref = {"reference_id": "AU-test", "action_type": "REGULAR_CASH_DIVIDEND",
               "region": "AU", "engine_fields": fields}
        schema = validate_reference_required_fields(ref)
        self.assertEqual(schema["schema_issues"], [])
        self.assertIn(FRANKING_FIELD, schema["spec_required"])
        no_franking = dict(fields)
        no_franking.pop(FRANKING_FIELD)
        ref2 = dict(ref, engine_fields=no_franking)
        schema2 = validate_reference_required_fields(ref2)
        self.assertTrue(any("missing_required_in_engine_fields:franking" in x for x in schema2["schema_issues"]))

    def test_registry_is_immutable_by_callers(self):
        before = {k: tuple(v) for k, v in REGION_REQUIRED_FIELDS["AU"].items()}
        view = required_fields_by_region()
        view["AU"]["REGULAR_CASH_DIVIDEND"] = ("tampered",)
        self.assertEqual({k: tuple(v) for k, v in REGION_REQUIRED_FIELDS["AU"].items()}, before)


if __name__ == "__main__":
    unittest.main()
