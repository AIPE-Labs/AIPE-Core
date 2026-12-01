# Validation scope, schema identifiers and limits

This note collects the statements about what the Core contract checker does,
how the schemas are identified and versioned, and what no Core check can
establish. It complements the [metadata conventions](metadata.md) and the
[architecture freeze](architecture-v0.1.md).

## Running the checker offline

Installing the package (`python -m pip install .`, or only its dependency with
`python -m pip install -r requirements-dev.txt`) needs a package index or cached wheels;
validation thereafter has no network dependency. The validator resolves all schema IDs
from the files shipped with the package and refuses unknown remote schemas. No
commercial software, account, API key or MCP server is required.

```sh
aipe-core validate examples/dab-10kw/engineering-state.json examples/dab-10kw/component-stress.json
python scripts/validate.py examples/dab-10kw/engineering-state.json   # from a checkout, without installing
python -m unittest discover -s tests -v
```

## The examples

[`examples/dab-10kw/engineering-state.json`](../examples/dab-10kw/engineering-state.json)
records requested 10 kW, 800 V to 400 V, 100 kHz design inputs. Empty component lists
and absent losses are intentional: no device selection, loss, efficiency, measurement or
simulation is fabricated. It is kept at `schema_version` 0.1.0 as the compatibility
fixture.

[`examples/dab-10kw/component-stress.json`](../examples/dab-10kw/component-stress.json)
and [`examples/inverter-100kw/component-stress.json`](../examples/inverter-100kw/component-stress.json)
are written by the generators in `examples/generators/`. They are ideal-switch
analytical results, labelled as such in their `provenance`; they are fixtures for the
contract, not designs. `examples/consumers.py` uses arbitrary component parameters and
its printed losses are not predictions for any real part.

## Schema identifiers and versions

JSON Schema draft 2020-12 is used throughout. The versioned schema base is
`https://raw.githubusercontent.com/AIPE-Labs/AIPE-Core/v<version>/schemas/`, which the
release tag makes resolvable. A released schema is immutable: a change of shape is
published under a new version and a new base. The package ships every supported release
(`aipe_core.SUPPORTED_VERSIONS`, currently 0.1.0 and 0.2.0) and chooses the schemas from
the document's `schema_version`; it never downloads one.
Domain repositories retain their own detailed schema versions; a mapping to
Core is not a domain-schema migration.

Breaking interchange changes require a new schema version, migration guidance
and review. No implementation repository depends on unreleased mutable schema
URLs at runtime. See [CONTRIBUTING.md](../CONTRIBUTING.md) and
[migration-0.2.md](migration-0.2.md).

## What the checker verifies

For an Engineering State: structure, units, formats, unique entity IDs, evidence
references, provenance cycles and basic consistency between the reported validation
status and the supporting evidence.

For a Component Stress document: structure and units, equal column lengths, ordered
intervals and events inside the timeline, waveforms that span the timeline, zero-mean
flux linkage, one stress record per symmetry class, winding and slot consistency; see
[component-stress.md](component-stress.md).

## What it cannot establish

It cannot prove that a cited measurement exists, an artifact is trustworthy, a
model is suitable, or a design is safe. Files and URLs named by evidence are
never fetched or executed. Physical engineering review and independent
solver/measurement validation remain explicit work.

## Policy

Power electronics is the first domain. The policy is **open-source first,
commercial compatible**: Core owns versioned interchange schemas and semantic
contracts; databases, solvers, workflows and agents remain independently
maintained repositories.
