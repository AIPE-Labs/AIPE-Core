"""Command line of the package.

``aipe-core validate FILE...``, ``aipe-core migrate IN OUT``, ``aipe-core self-test``,
``aipe-core examples`` and ``aipe-core describe FILE-OR-EXAMPLE``.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from . import __version__
from ._examples import example_names, example_path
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


def _source(name: str) -> Path:
    """A file path, or the name of a shipped example such as ``inverter-100kw/component-stress``."""
    return example_path(name) if name in example_names() else Path(name)


def describe(name: str) -> int:
    """Print a short summary of a document. Nothing is validated."""
    from .stress import ComponentStress, StressSet

    path = _source(name)
    document = load(path)
    kind = document_kind(document)
    print(f"{path}\n{kind.replace('-', ' ')}: {document.get('id')}")
    if kind == "engineering-state":
        print(f"  schema_version {document.get('schema_version')}, topology {document.get('converter', {}).get('topology')}")
        for key in ("semiconductors", "magnetics", "passives", "evidence", "component_stress"):
            print(f"  {key}: {len(document.get(key, []))}")
        return 0
    if kind == "component-stress-set":
        members = StressSet.from_dict(document, lambda artifact: load(path.parent / artifact["uri"])).members
        print(f"  weight basis: {document.get('weight_basis')}")
        for m in members:
            print(f"  {m.id}: role {m.role}, weight {m.weight}, {m.stress.operating_point.output_power:g} W, {m.stress.id}")
        return 0
    stress = ComponentStress.from_dict(document)
    point, source = stress.operating_point, stress.provenance
    print(f"  topology label: {stress.topology} (informative)")
    print(f"  operating point: {point.input_voltage:g} V in, {point.output_voltage:g} V out, {point.output_power:g} W, "
          f"{point.switching_frequency:g} Hz switching"
          + (f", {point.output_frequency:g} Hz output" if point.output_frequency else ""))
    print(f"  provenance: {source.method}, {source.fidelity}, by {source.producer_id} {source.producer_version}")
    print(f"  timeline: {stress.period:g} s holding {stress.switching_periods} switching period(s)")
    for name_, record in stress.switch_classes.items():
        members = [s.id for s in stress.members(name_)]
        print(f"  switches {name_} ({len(members)} positions: {', '.join(members)})")
        print(f"    blocks {record.blocking_voltage:g} V; {record.current_rms():.4g} A rms, {record.current_avg():.4g} A mean, "
              f"{record.current_peak_forward():.4g} A forward peak, {record.current_peak_reverse():.4g} A reverse peak")
        print(f"    per second: {record.event_rate('turn_on', 'hard'):.0f} hard turn-on, "
              f"{record.event_rate('turn_off', 'hard'):.0f} hard turn-off, "
              f"{record.event_rate('reverse_recovery'):.0f} reverse recovery ({record.commutation_basis})")
    for name_, record in stress.magnetic_classes.items():
        members = [s.id for s in stress.members(name_)]
        currents = ", ".join(f"{w} {c.rms():.4g} A rms / {c.peak():.4g} A peak" for w, c in record.winding_currents.items())
        print(f"  magnetics {name_} ({len(members)}: {', '.join(members)})")
        print(f"    {currents}; flux linkage {record.volt_seconds_peak_to_peak():.4g} V*s peak to peak, "
              f"DC bias {record.dc_bias_current:g} A")
    for name_, record in stress.capacitor_classes.items():
        members = [s.id for s in stress.members(name_)]
        charge = record.charge_ripple()
        print(f"  capacitors {name_} ({len(members)}: {', '.join(members)})")
        print(f"    {record.voltage_dc:g} V, {record.current_rms():.4g} A rms"
              + (f", charge ripple {charge:.4g} C" if charge is not None else ""))
    for kind_ in stress.other_kinds:
        print(f"  other kind (not interpreted): {kind_}")
    return 0


def main(argv: list[str] | None = None) -> int:
    try:
        return _main(argv)
    except BrokenPipeError:  # output piped into a command that stopped reading, such as head
        import os
        import sys
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 0


def _main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="aipe-core", description="AIPE Core document tools.")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("validate", help="validate Engineering State or Component Stress files")
    check.add_argument("files", nargs="+", type=Path)
    move = commands.add_parser("migrate", help="upgrade a 0.1.0 Engineering State to 0.2.0")
    move.add_argument("source", type=Path)
    move.add_argument("target", type=Path)
    test = commands.add_parser("self-test", help="check this installation: shipped schemas, examples, typed objects")
    test.add_argument("--strict", action="store_true",
                      help="fail when schema validation cannot be checked because jsonschema is missing")
    commands.add_parser("examples", help="list the example documents shipped with the package")
    show = commands.add_parser("describe", help="summarise a document: a file, or a shipped example by name")
    show.add_argument("document")
    args = parser.parse_args(argv)
    if args.command == "validate":
        return validate_files([_source(str(path)) for path in args.files])
    if args.command == "self-test":
        from .selftest import run
        return run(strict=args.strict)
    if args.command == "examples":
        for name in example_names():
            print(f"{name}\t{example_path(name)}")
        return 0
    if args.command == "describe":
        return describe(args.document)
    dump(migrate_state(load(args.source)), args.target)
    return validate_files([args.target])


if __name__ == "__main__":
    raise SystemExit(main())
