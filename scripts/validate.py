"""Validate AIPE Core documents from a checkout, without installing the package.

    python scripts/validate.py examples/dab-10kw/engineering-state.json

Kept for callers of Core 0.1, which load this file by path and call
``validate_state(state, schema_dir)``. New code should ``pip install`` the package and
use ``aipe_core.validate`` or the ``aipe-core`` command.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from aipe_core import load, validate, validate_component_stress, validate_state  # noqa: E402
from aipe_core.cli import validate_files  # noqa: E402
from aipe_core.schemas import schema_dir, validator_from  # noqa: E402

__all__ = ["ROOT", "load_json", "state_validator", "validate", "validate_component_stress", "validate_state"]

load_json = load


def state_validator(schema_directory: Path | None = None):
    """Engineering State validator for a schema directory (default: the current release)."""
    return validator_from(schema_directory or schema_dir(), "engineering-state")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("documents", nargs="+", type=Path)
    return validate_files(parser.parse_args().documents)


if __name__ == "__main__":
    raise SystemExit(main())
