# AGENTS.md

Guidance for people and coding agents working in this repository.

## What this repository is

AIPE Core is the shared contract of the AIPE repositories: JSON Schemas, a validator and
typed Python objects. Other repositories install it from PyPI (`aipe-core`) or from a git
tag. It contains no
topology model, solver, device data or agent.

## Layout

| Path | Content |
| --- | --- |
| `schemas/` | Schemas of the current release (0.2.0). Their `$id` is the raw GitHub URL at the release tag, so the files must stay at this path |
| `src/aipe_core/` | The package. `schemas/v0.1.0/` holds the frozen 0.1.0 schemas; the wheel also carries `schemas/` as `schemas/v0.2.0/` |
| `src/aipe_core/validation.py` | Schema and cross-reference checks for both documents |
| `src/aipe_core/stress.py`, `waveform.py` | Typed view of a Component Stress document and its reductions |
| `scripts/validate.py` | Path-based entry point kept for Core 0.1 callers; do not rename its functions |
| `src/aipe_core/selftest.py` | `aipe-core self-test`: the command the Registry declares as this package's self-test |
| `scripts/release_notes.py` | Used by the release workflow |
| `examples/` | Example documents, their generators (`generators/`, `generate.py`) and `consumers.py`. The wheel carries the documents (`aipe_core.load_example`) |
| `tests/` | `unittest` suites; no test needs the network |
| `docs/` | Contract, adoption guide, migration note, conventions, proposals |
| `contracts/` | Semantic contracts for databases, tools, skills and agents |
| `aipe.yaml` | Capability manifest read by AIPE-Registry |

## Commands

```sh
python -m pip install -e ".[validation]"
python -m unittest discover -s tests -v
python examples/generate.py --check
python examples/consumers.py examples/dab-10kw/component-stress.json examples/inverter-100kw/component-stress.json
aipe-core validate examples/*/*.json
aipe-core self-test --strict
```

## Rules

- A released schema is immutable. A change of shape needs a new version, a new `$id`
  base, a frozen copy of the previous release under `src/aipe_core/schemas/`, a
  migration function with tests, and a changelog entry.
- Keep the package light: Python 3.10+, pure Python, no required dependency. `jsonschema`
  is imported only when something is validated (extra `validation`); loading documents
  and the typed objects must keep working without it. Do not add a GPL-licensed
  dependency (use `jsonschema[format-nongpl]`, not `[format]`).
- Topology models do not belong here. The generators under `examples/` are fixtures for
  the contract; real models live in AIPE-Electrical-Design.
- The example files are generated. Change the generator, run `python examples/generate.py`
  and commit both; CI fails when they differ.
- Component code must not branch on `topology`. If a consumer needs something the
  contract does not carry, extend the contract.
- SI units and kelvin everywhere; quantities are `{value, unit}`; absent means unknown.
- Never invent component data, measurements or citations. Synthetic examples are
  labelled as such.
- Keep `scripts/validate.py`, `requirements-dev.txt`,
  `schemas/engineering-state.schema.json` and `examples/dab-10kw/engineering-state.json`
  at their paths: other repositories load them by path.

## Releasing

1. Set the version in `pyproject.toml` and `src/aipe_core/__init__.py`, add a
   `## <version> — <date>` section to `CHANGELOG.md`, and point the links in `README.md`
   at the new tag (they are absolute because the README is the PyPI project page; a test
   checks them). `aipe.yaml` names the version in `quickstart.install` and in its
   documentation links; a test checks that too. A patch release leaves the schemas and
   `CURRENT_VERSION` alone; `aipe.yaml` declares the contract line (`0.2.x`).
2. Merge to `main`. When the `Core contracts` workflow succeeds there, the `Release`
   workflow creates the tag `v<version>` and a GitHub Release with that changelog
   section, then uploads the sdist and wheel to PyPI. It does nothing when the tag exists
   or the changelog has no such section.
3. The upload uses PyPI Trusted Publishing: no token is stored anywhere. PyPI knows the
   publisher as project `aipe-core`, owner `AIPE-Labs`, repository `AIPE-Core`, workflow
   `release.yml`, environment `pypi`; do not rename any of these.
4. If the upload fails after the tag and Release exist, choose "Re-run failed jobs" on
   that run, or start the `Release` workflow by hand with the tag. A version that is
   already on PyPI is refused with an error, never skipped.
5. Tags are never moved and a PyPI version cannot be replaced. A mistake is fixed by a
   new version.
