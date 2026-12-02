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
python -m pip install "aipe-core[validation] @ git+https://github.com/AIPE-Labs/AIPE-Core@v0.2.1"
```

Without `[validation]` the package has no dependency: documents load and the typed
objects work, only `validate()` is unavailable.

From a checkout, for development:

```sh
python -m pip install -e ".[validation]"
```

## Usage

```sh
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
that a design is safe; see [docs/validation.md](docs/validation.md).

## Project Information

- Version: 0.2.1 (release tag `v0.2.1`; schemas of release 0.2.0; see [CHANGELOG.md](CHANGELOG.md))
- Status: Prototype (`aipe.yaml`: status `experimental`, maturity `prototype`)
- Developer: Fulong Li
- Organisation: Spirit Connect / AIPE Labs
- License: MIT ([LICENSE](LICENSE))

## Documentation

- [Component Stress contract](docs/component-stress.md) and its
  [design record](docs/proposals/0001-component-stress.md)
- [Adoption guide](docs/adoption-guide.md): what each AIPE repository changes to use 0.2.0
- [Migration from 0.1.0](docs/migration-0.2.md)
- [Engineering State schema](schemas/engineering-state.schema.json) and the domain
  schemas in `schemas/`
- [Metadata and SI conventions](docs/metadata.md)
- [Validation scope, schema identifiers and limits](docs/validation.md)
- [Database, Tool, Skill and Agent contracts](contracts/README.md)
- [Ecosystem architecture v0.1](docs/architecture-v0.1.md) (historical record)
- [Capability manifest](aipe.yaml) indexed by AIPE-Registry
- [CHANGELOG.md](CHANGELOG.md) · [CONTRIBUTING.md](CONTRIBUTING.md) · [AGENTS.md](AGENTS.md)
