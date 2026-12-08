# AIPE — Core

AIPE Core is the shared engineering language of **AI for Power Engineering**: versioned
JSON Schema 2020-12 interchange schemas, SI quantity and evidence conventions, and a
small Python package (`aipe_core`) to load, validate and read them. It defines two
documents:

- the **Engineering State**, a portable record of a design and its evidence;
- the **Component Stress**, what a circuit-level model hands to component-level models
  (device loss, magnetics, capacitors, thermal), independent of the topology.

Core contains no solver, topology model, database or agent code; those live in their own
AIPE repositories and declare their capabilities to
[AIPE-Registry](https://github.com/AIPE-Labs/AIPE-Registry).

## Features

- Installable package with the schemas as package data: `load`, `dump`, `validate`,
  `migrate_state`, and typed objects (`ComponentStress`, `SwitchStress`,
  `MagneticStress`, `CapacitorStress`, `Waveform`)
- Component Stress contract: operating point, component slots with symmetry classes,
  switch conduction intervals and switching events, winding currents and flux linkage,
  capacitor currents, each with provenance and fidelity
- One representation for both time scales: a DC-DC switching period and an inverter
  fundamental period are the same document shape
- Component Stress Sets: several operating points of one design with roles and weights,
  for sizing on the worst point and scoring on a weighted mean
- Engineering State schema covering project, requirements, architecture, converter,
  semiconductors, magnetics, passives, control, thermal, simulation, validation and
  evidence
- Offline checker that never downloads a schema; Core 0.1.0 documents remain valid
- Two worked examples generated in CI: a 10 kW dual active bridge and a 100 kW
  three-phase two-level inverter, plus four small models that consume them. The example
  documents ship with the package (`aipe_core.load_example`) as fixtures for consumers

## Installation

Python 3.10 or newer. The only dependency is the open-source `jsonschema` validator,
and it is optional; nothing needs a network connection, account or commercial software
after installation.

```sh
python -m pip install "aipe-core[validation]"
```

`aipe-core` alone has no dependency: documents load and the typed objects work, only
`validate()` is unavailable. The `validation` extra adds `jsonschema`.

A release can also be installed from its tag, without PyPI:

```sh
python -m pip install "aipe-core[validation] @ git+https://github.com/AIPE-Labs/AIPE-Core@v0.2.3"
```

From a checkout, for development:

```sh
python -m pip install -e ".[validation]"
```

## Usage

```sh
aipe-core self-test                                    # is this installation complete and consistent?
aipe-core describe inverter-100kw/component-stress     # summary of a shipped example, or of a file
aipe-core validate examples/dab-10kw/engineering-state.json examples/inverter-100kw/component-stress.json
```

```python
import aipe_core

stress = aipe_core.load_component_stress("examples/inverter-100kw/component-stress.json")
for slot, switch in stress.switches():
    print(slot.id, round(switch.current_rms(), 1), "A rms,", switch.blocking_voltage, "V")
```

Run the tests, regenerate the examples and run the example consumers:

```sh
python -m unittest discover -s tests -v
python examples/generate.py --check
python examples/consumers.py examples/dab-10kw/component-stress.json examples/inverter-100kw/component-stress.json
```

The checker verifies structure, units, formats, identifiers, references and internal
consistency. It does not prove that a measurement exists, that a model is suitable or
that a design is safe; see [docs/validation.md](https://github.com/AIPE-Labs/AIPE-Core/blob/v0.2.3/docs/validation.md).

## Project Information

- Version: 0.2.3 (release tag `v0.2.3`, [on PyPI](https://pypi.org/project/aipe-core/); schemas of release 0.2.0; see [CHANGELOG.md](https://github.com/AIPE-Labs/AIPE-Core/blob/v0.2.3/CHANGELOG.md))
- Status: Prototype (`aipe.yaml`: status `experimental`, maturity `prototype`)
- Developer: Fulong Li
- Organisation: Spirit Connect / AIPE Labs
- License: MIT ([LICENSE](https://github.com/AIPE-Labs/AIPE-Core/blob/v0.2.3/LICENSE))

## Documentation

- [Component Stress contract](https://github.com/AIPE-Labs/AIPE-Core/blob/v0.2.3/docs/component-stress.md) and its
  [design record](https://github.com/AIPE-Labs/AIPE-Core/blob/v0.2.3/docs/proposals/0001-component-stress.md)
- [Adoption guide](https://github.com/AIPE-Labs/AIPE-Core/blob/v0.2.3/docs/adoption-guide.md): what each AIPE repository changes to use Core 0.2
- [Migration from 0.1.0](https://github.com/AIPE-Labs/AIPE-Core/blob/v0.2.3/docs/migration-0.2.md)
- [Engineering State schema](https://github.com/AIPE-Labs/AIPE-Core/blob/v0.2.3/schemas/engineering-state.schema.json) and the domain
  schemas in `schemas/`
- [Metadata and SI conventions](https://github.com/AIPE-Labs/AIPE-Core/blob/v0.2.3/docs/metadata.md)
- [Validation scope, schema identifiers and limits](https://github.com/AIPE-Labs/AIPE-Core/blob/v0.2.3/docs/validation.md)
- [Database, Tool, Skill and Agent contracts](https://github.com/AIPE-Labs/AIPE-Core/blob/v0.2.3/contracts/README.md)
- [Ecosystem architecture v0.1](https://github.com/AIPE-Labs/AIPE-Core/blob/v0.2.3/docs/architecture-v0.1.md) (historical record)
- [Capability manifest](https://github.com/AIPE-Labs/AIPE-Core/blob/v0.2.3/aipe.yaml) indexed by AIPE-Registry
- [CHANGELOG.md](https://github.com/AIPE-Labs/AIPE-Core/blob/v0.2.3/CHANGELOG.md) · [CONTRIBUTING.md](https://github.com/AIPE-Labs/AIPE-Core/blob/v0.2.3/CONTRIBUTING.md) · [AGENTS.md](https://github.com/AIPE-Labs/AIPE-Core/blob/v0.2.3/AGENTS.md)
