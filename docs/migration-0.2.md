# Migrating from Core 0.1.0 to 0.2.0

## Summary

- Nothing a 0.1.0 consumer relies on is removed. A 0.1.0 Engineering State stays valid
  as 0.1.0, and the 0.1.0 schemas stay at their tagged URLs.
- 0.2.0 adds an installable Python package, the Component Stress document, and a few
  optional fields.

## What changed

| Area | 0.1.0 | 0.2.0 |
| --- | --- | --- |
| Use from Python | Load `scripts/validate.py` by path from a checkout | `pip install "aipe-core[validation]"` (from PyPI since 0.2.2; or `"aipe-core[validation] @ git+https://github.com/AIPE-Labs/AIPE-Core@v0.2.2"`), then `import aipe_core` |
| Validator dependency | `jsonschema[format]` (pulls the GPL-licensed `rfc3987`) | `jsonschema[format-nongpl]`, as the optional extra `validation`; the same formats are checked |
| Schemas | `schemas/*.schema.json` in the repository | The same files, also shipped inside the package: `aipe_core.schema_dir("0.2.0")` and, frozen, `aipe_core.schema_dir("0.1.0")` |
| Schema `$id` base | `https://raw.githubusercontent.com/AIPE-Labs/AIPE-Core/v0.1.0/schemas/` | `https://raw.githubusercontent.com/AIPE-Labs/AIPE-Core/v0.2.0/schemas/` |
| Engineering State `schema_version` | `0.1.0` | `0.2.0` (0.1.0 still accepted by the validator) |
| Units of a generic quantity | 19 | 32: adds `C`, `V*s`, `J/K`, `V/s`, `A/s`, `1/s`, `A/m`, `A/m^2`, `W/m^2/K`, `W/m^3`, `J/m^3`, `H/m`, `Ohm*m` |
| Operating point | DC quantities | Optional `output_frequency`, `output_phase_count`, `displacement_angle` |
| Artifact | `uri`, `media_type`, `sha256`, `description` | Optional `size_bytes`, `role` |
| Engineering State | | Optional `component_stress`: references to Component Stress documents or sets |
| New documents | | Component Stress and Component Stress Set, see [component-stress.md](component-stress.md) |
| Command line | `python scripts/validate.py FILE` | The same, and `aipe-core validate FILE...`, `aipe-core migrate IN OUT` after installation |

## Engineering State

Every 0.1.0 field keeps its name, unit and meaning. To upgrade a document:

```python
import aipe_core
state = aipe_core.load("engineering-state.json")      # 0.1.0
state = aipe_core.migrate_state(state)                # copy with schema_version 0.2.0
assert aipe_core.validate(state) == []
```

or `aipe-core migrate old.json new.json`. The migration only changes `schema_version`;
it is safe to run on a 0.2.0 state. There is no downgrade: a 0.2.0 state that uses a new
unit or field has no 0.1.0 form.

You do not have to migrate. `aipe_core.validate` and `validate_state` read
`schema_version` and check a 0.1.0 state against the frozen 0.1.0 schemas. A state with
any other version is rejected.

## Code that loads `scripts/validate.py` by path

It keeps working against a 0.2.0 checkout:

- `scripts/validate.py` still defines `ROOT`, `load_json`, `state_validator` and
  `validate_state(state, schema_dir=None)` and still runs with only
  `requirements-dev.txt` installed.
- `validate_state(state, core_dir / "schemas")` with a 0.1.0 state is checked against
  the 0.1.0 schemas shipped in `src/aipe_core/schemas/v0.1.0/`, because the `schemas/`
  directory now holds 0.2.0.
- Diagnostics for a 0.1.0 state are unchanged, with one exception: a state whose
  `schema_version` is not a supported release is now reported against the newest
  release (`'0.2.0' was expected`).

The path-based entry point is kept for compatibility and will be removed in a later
release. Install the package instead; see the [adoption guide](adoption-guide.md).

## Vendored copies of the schemas

A repository that vendored the 0.1.0 schema files can delete them once it depends on
the package: `aipe_core.schema_dir("0.1.0")` holds the same fourteen files with the same
`$id` values, and `aipe_core.validate_state` is the function the copies re-implemented.

## Stability

0.2.0 is a pre-1.0 release. The Engineering State part is unchanged in shape and is
expected to stay so. The Component Stress contract is new and may still change in 0.3
where adoption shows a gap; any such change will come with a migration function and a
changelog entry.
