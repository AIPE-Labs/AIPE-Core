# Changelog

## 0.2.3 — 2026-12-09

Patch release. The schemas are unchanged (release 0.2.0).

- `aipe-core self-test` (also `python -m aipe_core self-test`): checks an installation
  without network, checkout or files of the caller. It validates the shipped example
  documents against the shipped schemas, checks that invalid documents are rejected,
  that typed objects write back the documents they read, and two reference values. A
  pass shows that the installation is complete and consistent, nothing more. Without
  `jsonschema` the validation checks are reported as skipped and the result is a pass;
  `--strict` makes that a failure.
- `aipe-core examples` lists the shipped example documents; `aipe-core describe NAME`
  prints a summary of a shipped example or of a file; `aipe-core validate` accepts
  example names.
- `aipe.yaml` declares `quickstart` (install, self-test, first command) and `tasks` for
  the AIPE-Registry task index (Registry 0.3). CI validates the manifest with Registry v0.3.1.
- Release workflow: the "already on PyPI" check reads the project-level release list
  instead of the per-version address, which can answer with a stale "not found".

## 0.2.2 — 2026-12-04

Patch release. The package and the schemas are unchanged; this release publishes itself.

- `aipe-core` is published on PyPI: `pip install aipe-core`, or
  `pip install "aipe-core[validation]"` for the validator. Installing from a git tag
  keeps working.
- The release workflow uploads the sdist and wheel to PyPI after it has created the tag
  and the GitHub Release, by Trusted Publishing (no stored token). A failed upload can
  be repeated with "Re-run failed jobs" or by running the workflow by hand for the tag;
  a version already on PyPI is refused, and a tag that does not match the package
  version at its commit is refused.
- CI builds the sdist and wheel on every pull request and checks their metadata.
- The links in `README.md` are absolute and pinned to the release tag, so that the PyPI
  project page resolves them.

## 0.2.1 — 2026-12-02

Patch release. The schemas are unchanged (release 0.2.0).

- `aipe.yaml` declares `compatibility.core: "0.2.x"` and `engineering_state: "0.2.x"`.
  AIPE-Registry accepts this line from its v0.2.0. Repositories that validate their
  manifest together with Core's need it: with `0.1.x` declared here, a repository on
  `0.2.x` was rejected. A repository still on `0.1.x` that validates this way needs
  AIPE-Registry v0.2.1.
- The example documents ship with the package: `aipe_core.example_names()`,
  `example_path(name)` and `load_example(name)`, for example
  `load_example("inverter-100kw/component-stress")`. Consumers can test against Core's
  own fixtures at the version they pin instead of keeping copies. The wheel grows from
  about 50 kB to about 105 kB (225 kB of JSON, compressed).
- CI validates the manifest with the AIPE-Registry validator.

## 0.2.0 — 2026-12-01

Core becomes an installable package and gains a topology-independent contract between
circuit-level and component-level models.

Added

- Python package `aipe_core`, installable from the release tag
  (`pip install "aipe-core @ git+https://github.com/AIPE-Labs/AIPE-Core@v0.2.0"`). It ships
  the schemas as package data and provides `load`, `dump`, `validate`, `check`,
  `migrate_state`, the `aipe-core` command, and typed objects. Pure Python, Python 3.10+,
  no required dependency: loading documents and the typed objects need only the standard
  library. Validation needs the extra `aipe-core[validation]` (`jsonschema`).
- Component Stress document (`schemas/component-stress.schema.json`,
  [docs/component-stress.md](docs/component-stress.md)): operating point, provenance with
  method and fidelity, component slots with symmetry classes, switch conduction intervals
  and switching events, winding currents with flux linkage and DC bias, capacitor
  currents. One timeline holds both time scales: the switching period of a DC-DC
  converter or the fundamental period of an inverter.
- Component Stress Set (`schemas/component-stress-set.schema.json`): an ordered set of
  documents of one design at several operating points, each with a role and an optional
  weight; `StressSet.worst` and `StressSet.weighted_mean`.
- `to_dict` on `ComponentStress`, `StressSet` and their parts; `dump` and `dumps` accept
  the typed objects, so a producer builds objects and never assembles a dictionary by
  hand. Reading and writing the example files gives the same bytes.
- `slots` and `stress` accept kinds beyond switches, magnetics and capacitors; a consumer
  ignores kinds it does not know, so a later release can add one without a breaking
  change.
- Worked examples generated and checked in CI: the 10 kW dual active bridge and a 100 kW
  three-phase two-level inverter (800 V DC link, 400 V, 50 Hz, 10.05 kHz), with four
  small consumer models (device loss, thermal, magnetics, capacitor) that run unchanged
  on both.
- Engineering State 0.2.0, a superset of 0.1.0: thirteen more units (`C`, `V*s`, `J/K`,
  `V/s`, `A/s`, `1/s`, `A/m`, `A/m^2`, `W/m^2/K`, `W/m^3`, `J/m^3`, `H/m`, `Ohm*m`),
  optional AC fields on an operating point (`output_frequency`, `output_phase_count`,
  `displacement_angle`), optional `size_bytes` and `role` on an artifact, and optional
  `component_stress` references.
- [Adoption guide](docs/adoption-guide.md) for the consumer repositories and
  [migration note](docs/migration-0.2.md).
- Release workflow: after CI succeeds on `main`, the tag and GitHub Release for the
  version in `pyproject.toml` are created from this changelog.

Changed

- Schema `$id` and `$ref` values in `schemas/` use
  `https://raw.githubusercontent.com/AIPE-Labs/AIPE-Core/v0.2.0/schemas/`.
- The validator dependency is `jsonschema[format-nongpl]` instead of `jsonschema[format]`
  (also in `requirements-dev.txt`), which no longer installs the GPL-licensed `rfc3987`.
  The same formats (`date-time`, `uri`, `uri-reference`) are checked.
- `scripts/validate.py` is now a thin wrapper over the package. Its functions and
  diagnostics are unchanged, except that an unsupported `schema_version` is reported
  against 0.2.0.

Compatibility

- The 0.1.0 schemas remain at their tagged URLs and are shipped unchanged in the
  package. A 0.1.0 Engineering State validates as 0.1.0 without modification;
  `migrate_state` upgrades it to 0.2.0.
- `aipe.yaml` still declares `core: 0.1.x` because AIPE-Registry 0.1.0 accepts no other
  value.
- The Component Stress contract is new and may change in 0.3 where adoption shows a gap;
  such a change will come with a migration function.

Removed

- `docs/ecosystem-audit.json`, a one-off audit from October 2026 that named the
  pre-transfer repository locations and was referenced by nothing.

## 0.1.0 — 2026-11-27

First tagged release.

- Define offline JSON Schema 2020-12 Engineering State and domain boundaries.
- Specify SI quantities, evidence, provenance, attribution and semantic contracts.
- Add a synthetic 10 kW DAB requirement example without physical performance claims.
- Add reference/status validation, negative tests and open-source CI.
- Record the ecosystem architecture freeze and audit.
- Move the repository to the `AIPE-Labs` organisation. Schema `$id` and `$ref`
  values now use `https://raw.githubusercontent.com/AIPE-Labs/AIPE-Core/v0.1.0/schemas/`,
  which this release tag makes resolvable. The earlier
  `FulongLi/AIPE-Core` identifiers were never published under a tag;
  repositories that vendored them should refresh their copy from this release.
