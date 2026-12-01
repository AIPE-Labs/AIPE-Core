"""Command line: ``aipe-core validate FILE...`` and ``aipe-core migrate IN OUT``."""

from __future__ import annotations

import argparse
from pathlib import Path

from . import __version__
from ._json import dump, load
from .migrate import migrate_state
from .validation import document_kind, validate


def validate_files(paths: list[Path]) -> int:
    failed = False
    for path in paths:
        try:
            document = load(path)
            errors = validate(document)
        except (OSError, ValueError) as error:
            errors = [str(error)]
        if errors:
            failed = True
            print(f"FAIL {path}")
            for error in errors:
                print(f"  {error}")
        else:
            kind = document_kind(document).replace("-", " ")
            print(f"PASS {path} ({kind}: structure and references; no physical validation)")
    return int(failed)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="aipe-core", description="AIPE Core document tools.")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("validate", help="validate Engineering State or Component Stress files")
    check.add_argument("files", nargs="+", type=Path)
    move = commands.add_parser("migrate", help="upgrade a 0.1.0 Engineering State to 0.2.0")
    move.add_argument("source", type=Path)
    move.add_argument("target", type=Path)
    args = parser.parse_args(argv)
    if args.command == "validate":
        return validate_files(args.files)
    dump(migrate_state(load(args.source)), args.target)
    return validate_files([args.target])


if __name__ == "__main__":
    raise SystemExit(main())
