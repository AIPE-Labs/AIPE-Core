"""Self-test of an installed aipe-core: ``aipe-core self-test``.

It needs no network, no checkout and no file of the caller. It checks that the schemas
and example documents shipped with the package are present and agree with each other
and with the typed objects.

A pass shows that this installation is complete and internally consistent. It does not
show that any document of yours is valid, and nothing about physical correctness.
"""

from __future__ import annotations

import copy
import math
import time

from . import __version__
from ._examples import example_names, example_path, load_example
from .migrate import migrate_state
from .schemas import CURRENT_VERSION, SUPPORTED_VERSIONS, schema_dir
from .stress import ComponentStress, StressSet

_EXPECTED_SCHEMAS = {"0.1.0": 14, "0.2.0": 16}


def _checks_without_validator():
    for version in SUPPORTED_VERSIONS:
        count = len(list(schema_dir(version).glob("*.schema.json")))
        yield (f"schemas of release {version} are shipped ({count} files)", count == _EXPECTED_SCHEMAS[version])
    names = example_names()
    yield (f"example documents are shipped ({len(names)})", len(names) == 5)
    for name in names:
        document = load_example(name)
        kind = document.get("kind", "engineering-state")
        if kind == "component-stress":
            typed = ComponentStress.from_dict(document)
            yield (f"{name}: typed objects write the document they were read from",
                   typed.to_dict() == document and ComponentStress.from_dict(typed.to_dict()) == typed)
        elif kind == "component-stress-set":
            folder = example_path(name).parent
            typed = StressSet.from_dict(document, lambda artifact: load_example(
                f"{folder.name}/{artifact['uri'].removesuffix('.json')}"))
            yield (f"{name}: set of {len(typed.members)} members reads and writes back", typed.to_dict() == document)
    dab = ComponentStress.from_dict(load_example("dab-10kw/component-stress"))
    series = dab.magnetic_classes["class.series-inductor"].winding_currents["winding.series-inductor"]
    yield ("dab-10kw: series current is 13.6775 A rms, 14.2857 A peak (lossless phase-shift benchmark)",
           abs(series.rms() - 13.6775) < 1e-3 and abs(series.peak() - 100 / 7) < 1e-6)
    inverter = ComponentStress.from_dict(load_example("inverter-100kw/component-stress"))
    switch = inverter.switch_classes["class.bridge-switch"]
    yield ("inverter-100kw: six switch positions share one class; three of them carry P / V_dc = 125 A",
           len(list(inverter.switches())) == 6 and abs(3 * switch.current_avg() - 125.0) < 0.05)
    shifted = [stress.current_rms() for _, stress in inverter.switches()]
    yield ("inverter-100kw: every time-shifted position sees the same rms current",
           max(shifted) - min(shifted) < 1e-6 * max(shifted) and math.isfinite(max(shifted)))


def _checks_with_validator():
    from .validation import validate

    for name in example_names():
        errors = validate(load_example(name))
        yield (f"{name}: valid against the shipped schemas", not errors)
    state = load_example("dab-10kw/engineering-state")
    yield ("a 0.1.0 Engineering State migrates to 0.2.0 and stays valid",
           state["schema_version"] == "0.1.0" and not validate(migrate_state(state)))
    broken = copy.deepcopy(load_example("dab-10kw/component-stress"))
    broken["stress"]["switches"][0]["conduction"]["i_start"]["unit"] = "mA"
    broken_set = copy.deepcopy(load_example("dab-10kw/component-stress-set"))
    del broken_set["weight_basis"]
    yield ("documents with a wrong unit or a missing field are rejected",
           bool(validate(broken)) and bool(validate(broken_set)))


def run(strict: bool = False) -> int:
    """Print one line per check; return 0 when every check that ran passed.

    Without ``jsonschema`` the schema-validation checks cannot run. They are reported as
    skipped and the result is still a pass, because loading documents and the typed
    objects are all that such an installation promises. ``strict`` turns the skip into a
    failure; use it wherever validation is expected to work.
    """
    started = time.perf_counter()
    print(f"aipe-core {__version__} self-test (schema release {CURRENT_VERSION})")
    failed = 0

    def report(checks) -> None:
        nonlocal failed
        try:
            for text, passed in checks:
                print(f"  {'ok  ' if passed else 'FAIL'} {text}")
                failed += not passed
        except ImportError:
            raise
        except Exception as error:  # a broken installation must end as a failed test, not a traceback
            print(f"  FAIL unexpected {type(error).__name__}: {error}")
            failed += 1

    report(_checks_without_validator())
    skipped = False
    try:
        report(_checks_with_validator())
    except ImportError:
        skipped = True
        print(f"  {'FAIL' if strict else 'skip'} schema validation: jsonschema is not installed "
              '(pip install "aipe-core[validation]")')
        failed += strict
    seconds = time.perf_counter() - started
    if failed:
        print(f"FAILED: {failed} check(s) failed in {seconds:.1f} s. This installation is incomplete or inconsistent.")
        return 1
    scope = ("loading and the typed objects were checked; schema validation was NOT checked"
             if skipped else "schemas, shipped examples and typed objects agree")
    print(f"PASSED in {seconds:.1f} s: {scope}.")
    print("A pass shows that this installation is complete and consistent. It does not validate your own")
    print("documents (use: aipe-core validate FILE) and says nothing about physical correctness.")
    return 0
