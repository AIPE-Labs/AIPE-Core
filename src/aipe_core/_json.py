"""Strict JSON reading and deterministic writing for Core documents."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any


def _reject_constant(value: str) -> None:
    raise ValueError(f"Non-finite JSON number: {value}")


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def loads(text: str) -> Any:
    """Parse JSON; NaN, Infinity and duplicate object keys are errors."""
    return json.loads(text, parse_constant=_reject_constant, object_pairs_hook=_unique_keys)


def load(path: str | Path) -> Any:
    """Read one Core document (Engineering State or Component Stress) from a JSON file."""
    return loads(Path(path).read_text(encoding="utf-8"))


def _encode(value: Any, indent: int) -> str:
    pad = "  " * indent
    if isinstance(value, dict) and value:
        items = (f'{pad}  {json.dumps(key, ensure_ascii=False)}: {_encode(item, indent + 1)}'
                 for key, item in value.items())
        return "{\n" + ",\n".join(items) + f"\n{pad}}}"
    if isinstance(value, list) and value and any(isinstance(item, (dict, list)) for item in value):
        return "[\n" + ",\n".join(f"{pad}  {_encode(item, indent + 1)}" for item in value) + f"\n{pad}]"
    return json.dumps(value, allow_nan=False, ensure_ascii=False)


def dumps(document: Any) -> str:
    """Serialise deterministically: two-space indentation, arrays of scalars on one line.

    Accepts a document dictionary or a typed object with ``to_dict`` (``ComponentStress``,
    ``StressSet``). Waveform columns stay readable in a diff this way. Non-finite numbers
    are errors.
    """
    if hasattr(document, "to_dict"):
        document = document.to_dict()
    return _encode(document, 0) + "\n"


def dump(document: Any, path: str | Path) -> None:
    Path(path).write_text(dumps(document), encoding="utf-8")


def non_finite_paths(value: Any, path: str = "$") -> list[str]:
    """Paths of host-language infinities or NaN, which JSON Schema accepts as numbers."""
    if isinstance(value, float) and not math.isfinite(value):
        return [path]
    found: list[str] = []
    if isinstance(value, dict):
        for key, item in value.items():
            found += non_finite_paths(item, f"{path}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            found += non_finite_paths(item, f"{path}[{index}]")
    return found
