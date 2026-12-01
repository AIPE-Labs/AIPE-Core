"""AIPE Core: shared schemas, validation and typed objects for AI for Power Engineering.

>>> import aipe_core
>>> document = aipe_core.load("examples/dab-10kw/component-stress.json")
>>> aipe_core.validate(document)
[]
>>> stress = aipe_core.ComponentStress.from_dict(document)
"""

from __future__ import annotations

from pathlib import Path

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
)
from .waveform import Waveform

__version__ = "0.2.0"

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
    "SwitchStress",
    "SwitchingEvent",
    "ValidationError",
    "Waveform",
    "Winding",
    "check",
    "document_kind",
    "dump",
    "dumps",
    "load",
    "load_component_stress",
    "loads",
    "migrate_state",
    "schema_base",
    "schema_dir",
    "validate",
    "validate_component_stress",
    "validate_state",
    "validator",
]


def load_component_stress(path: str | Path) -> ComponentStress:
    """Read, validate and type a Component Stress file; raises :class:`ValidationError`."""
    document = load(path)
    errors = validate_component_stress(document)
    if errors:
        raise ValidationError(errors)
    return ComponentStress.from_dict(document)
