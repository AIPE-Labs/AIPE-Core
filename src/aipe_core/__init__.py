"""AIPE Core: shared schemas, validation and typed objects for AI for Power Engineering.

>>> import aipe_core
>>> document = aipe_core.load("examples/dab-10kw/component-stress.json")
>>> aipe_core.validate(document)
[]
>>> stress = aipe_core.ComponentStress.from_dict(document)
"""

from __future__ import annotations

from pathlib import Path

from ._examples import example_names, example_path, load_example
from ._json import dump, dumps, load, loads
from .migrate import migrate_state
from .schemas import CURRENT_VERSION, SUPPORTED_VERSIONS, schema_base, schema_dir, validator
from .stress import (
    CapacitorStress,
    ComponentStress,
    ConductionInterval,
    MagneticStress,
    OperatingPoint,
    Provenance,
    Slot,
    StressSet,
    StressSetMember,
    SwitchingEvent,
    SwitchStress,
    Winding,
)
from .validation import (
    ValidationError,
    check,
    document_kind,
    validate,
    validate_component_stress,
    validate_state,
    validate_stress_set,
)
from .waveform import Waveform

__version__ = "0.2.1"

__all__ = [
    "CURRENT_VERSION",
    "SUPPORTED_VERSIONS",
    "CapacitorStress",
    "ComponentStress",
    "ConductionInterval",
    "MagneticStress",
    "OperatingPoint",
    "Provenance",
    "Slot",
    "StressSet",
    "StressSetMember",
    "SwitchStress",
    "SwitchingEvent",
    "ValidationError",
    "Waveform",
    "Winding",
    "check",
    "document_kind",
    "dump",
    "dumps",
    "example_names",
    "example_path",
    "load",
    "load_component_stress",
    "load_example",
    "load_stress_set",
    "loads",
    "migrate_state",
    "schema_base",
    "schema_dir",
    "validate",
    "validate_component_stress",
    "validate_state",
    "validate_stress_set",
    "validator",
]


def load_component_stress(path: str | Path, validate: bool = True) -> ComponentStress:
    """Read and type a Component Stress file.

    With ``validate=True`` (default) the document is checked first and
    :class:`ValidationError` is raised on any diagnostic; this needs ``jsonschema``.
    ``validate=False`` skips the check, for documents already validated or built in memory.
    """
    document = load(path)
    if validate:
        check(document)
    return ComponentStress.from_dict(document)


def load_stress_set(path: str | Path, validate: bool = True) -> StressSet:
    """Read a Component Stress Set; members given by reference are read relative to the file."""
    path = Path(path)
    document = load(path)
    if validate:
        check(document)

    def resolve(artifact):
        member = load(path.parent / artifact["uri"])
        if validate:
            check(member)
        return member

    return StressSet.from_dict(document, resolve)
