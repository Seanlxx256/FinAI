# CA architecture hardening — phase 1 (2026-12-28)

Starting from the architecture review's top priority: collapse the several CA
field/required lists into one schema registry, then carry a run provenance
envelope into daily snapshots.

## Single field registry

`d2d/ca_field_registry.py` is now the canonical source for:

- 11 canonical action types and their engine mappings;
- US/base required fields, plus region additions (`AU`: `franking` for
  `REGULAR_CASH_DIVIDEND`, `SPECIAL_CASH_DIVIDEND`, `RETURN_OF_CAPITAL`);
- field aliases used by runtime stopping / review;
- extraction `field_kinds`;
- daily `SUBSTANTIVE_FIELDS`;
- `SCHEMA_VERSION = "ca-field-registry-v1"` and the franking field schema.

Consumers now derive from the registry instead of carrying their own copies:

- `d2d/ca_engine_spec.py` — compatibility facade; `ENGINE_REQUIRED_FIELDS`,
  `ENGINE_ACTION_TYPE`, `required_fields(action, region=...)`;
- `d2d/ca_region_spec.py` — compatibility facade for the region-aware API;
- `d2d/ca_profiles.py` — `field_kinds` and required-field aliases loaded from
  the registry (the 11 inline field-kind dictionaries are removed);
- `tools/run_ca_daily_batch.py` — `SUBSTANTIVE_FIELDS` imported from the
  registry;
- `tools/build_daily_webapp.py` — still derives `required_fields` via
  `ENGINE_REQUIRED_FIELDS` (US view).

`tests/test_ca_field_registry.py` guards equality between registry and profile
fields, aliases and daily substantive gates. Adding a new CA field/family should
start in `ca_field_registry.py`; changing a regional requirement should start
with `required_fields_for_region` / `FRANKING_ACTIONS`.

## Run provenance envelope

Daily snapshots now include a `provenance` object:

- `schema_version` — `ca-field-registry-v1`;
- `config_hash` — SHA-256 over canonical JSON of `{schema_version, policy, runtime}`;
- `pipeline_version` — `ca-daily-watch-v1`;
- `model` / `web_search` / `budgets`;
- `required_fields_by_region` — cheap schema-count fingerprint.

`build_snapshot(..., provenance=...)` fills `schema_version` even for older
callers. `model` and `web_search` remain at top level for compatibility.

This does **not** retroactively rewrite the 2026-12-23 and 2026-12-24 historical
snapshots; they keep their original model/config (and lack the new provenance
block). Future runs carry it automatically.

## Still pending (next phases)

1. **Canonical event ledger**: immutable observation/version records, snapshots
   as materialised views; cross-day changes must be comparable only when
   provenance/config hash is known (currently 12/23 is DeepSeek, 12/24 is sol,
   default is now mini).
2. **Global web-search budget/candidate gate**: per-ticker caps exist, but no
   run-level budget, priority or cost observability.
3. Migrate remaining legacy schema material (`ca_action_spec.py` minimal fields,
   `data/ca-field-schema.json`, older docs) or mark it explicitly deprecated.
4. Region-aware extraction profiles + AU GT/live pipeline (franking is currently
   schema/evaluator-ready only).

## Verification

`python3 -m unittest discover -s tests` → **1163 OK (2 skipped)** after the
registry + provenance change; `node --check webapp/daily.js` and
`tests/test_daily_calendar.js` remain green.
