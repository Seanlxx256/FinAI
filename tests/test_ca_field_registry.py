import unittest

from d2d.ca_field_registry import (
    ACTIONS,
    ACTION_TYPES,
    ENGINE_ACTION_TYPE,
    ENGINE_REQUIRED_FIELDS,
    SUBSTANTIVE_FIELDS,
    field_kinds_for,
    required_field_aliases,
    required_fields_for_region,
    SCHEMA_VERSION,
)
from d2d.ca_profiles import PROFILES_BY_ACTION, _REQUIRED_FIELD_ALIASES
from d2d.ca_engine_spec import ENGINE_ACTION_TYPE as ENGINE_ACTION_TYPE_COMPAT
from d2d.ca_engine_spec import ENGINE_REQUIRED_FIELDS as ENGINE_REQUIRED_FIELDS_COMPAT
from tools.run_ca_daily_batch import SUBSTANTIVE_FIELDS as DAILY_SUBSTANTIVE_FIELDS


class CAFieldRegistryTests(unittest.TestCase):
    def test_registry_covers_all_canonical_actions(self):
        self.assertEqual(tuple(ACTIONS), ACTION_TYPES)
        self.assertEqual(set(ACTIONS), set(PROFILES_BY_ACTION))
        self.assertTrue(SCHEMA_VERSION.startswith("ca-field-registry-"))
        self.assertEqual(ENGINE_ACTION_TYPE_COMPAT, ENGINE_ACTION_TYPE)
        self.assertEqual(ENGINE_REQUIRED_FIELDS_COMPAT, ENGINE_REQUIRED_FIELDS)

    def test_profile_engine_fields_and_field_kinds_come_from_registry(self):
        for action, schema in ACTIONS.items():
            profile = PROFILES_BY_ACTION[action]
            self.assertEqual(profile.engine_fields, schema.required_fields)
            self.assertEqual(profile.field_kinds, field_kinds_for(action))
            for req in schema.required_fields:
                self.assertEqual(required_field_aliases(action, req),
                                 _REQUIRED_FIELD_ALIASES.get(action, {}).get(req, (req,)))

    def test_daily_substantive_fields_are_registry_backed(self):
        self.assertIs(DAILY_SUBSTANTIVE_FIELDS, SUBSTANTIVE_FIELDS)
        self.assertEqual(set(SUBSTANTIVE_FIELDS), set(ACTIONS))
        for action, schema in ACTIONS.items():
            self.assertEqual(SUBSTANTIVE_FIELDS[action], schema.substantive_fields)

    def test_us_and_au_required_are_derived_from_one_schema(self):
        for action, schema in ACTIONS.items():
            us = required_fields_for_region(action, "US")
            self.assertEqual(us, schema.required_fields)
            au = required_fields_for_region(action, "AU")
            if action in {"REGULAR_CASH_DIVIDEND", "SPECIAL_CASH_DIVIDEND", "RETURN_OF_CAPITAL"}:
                self.assertEqual(au, schema.required_fields + ("franking",))
            else:
                self.assertEqual(au, schema.required_fields)

    def test_required_fields_are_known_field_names_or_identity(self):
        identity = {"issuer_identity", "parent_identity", "target_identity", "acquirer_identity"}
        for action, schema in ACTIONS.items():
            kinds = schema.field_kinds
            for req in schema.required_fields:
                self.assertTrue(req in kinds or req in identity, f"{action}: {req} missing from schema")


if __name__ == "__main__":
    unittest.main()
