"""The example documents of this release, shipped with the package as test fixtures.

A consumer's test can use Core's own documents at the version it pins instead of
keeping a copy::

    import aipe_core
    stress = aipe_core.ComponentStress.from_dict(aipe_core.load_example("inverter-100kw/component-stress"))
    path = aipe_core.example_path("dab-10kw/component-stress-set")   # members are next to it

They are synthetic ideal-switch fixtures for the contract, not designs.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ._json import load

_PACKAGE = Path(__file__).resolve().parent
_FOLDERS = ("dab-10kw", "inverter-100kw")


def _root() -> Path:
    packaged = _PACKAGE / "examples"
    # Source checkout: the documents live in the repository's examples/ directory.
    return packaged if packaged.is_dir() else _PACKAGE.parents[1] / "examples"


def example_names() -> list[str]:
    """Names of the shipped documents, for example ``"dab-10kw/component-stress"``."""
    root = _root()
    return sorted(f"{folder}/{path.stem}" for folder in _FOLDERS for path in (root / folder).glob("*.json"))


def example_path(name: str) -> Path:
    """Path of a shipped example document. The file is read-only data: copy it before changing it."""
    path = _root() / f"{name}.json"
    if name not in example_names():
        raise KeyError(f"No example document {name!r}; available: {', '.join(example_names())}")
    return path


def load_example(name: str) -> Any:
    """The example document as a new dictionary; safe to modify."""
    return load(example_path(name))
