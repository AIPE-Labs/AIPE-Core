"""Write the Component Stress examples. Run from the repository root:

    python examples/generate.py            # rewrite the example files
    python examples/generate.py --check    # fail if a committed file differs

CI runs the check, so the committed examples are always what the generators produce.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE / "generators"), str(HERE.parent / "src")]

import dab_sps  # noqa: E402
import three_phase_inverter  # noqa: E402

import aipe_core  # noqa: E402

TARGETS = {
    "dab-10kw/component-stress.json": dab_sps.build,
    "inverter-100kw/component-stress.json": three_phase_inverter.build,
}


def main() -> int:
    check = "--check" in sys.argv[1:]
    status = 0
    for name, build in TARGETS.items():
        document = build()
        errors = aipe_core.validate(document)
        text = aipe_core.dumps(document)
        path = HERE / name
        if errors:
            status = 1
            print(f"FAIL {name}: " + "; ".join(errors[:5]))
        elif check:
            same = path.is_file() and path.read_text(encoding="utf-8") == text
            status |= not same
            print(f"{'PASS' if same else 'FAIL'} {name} {'matches' if same else 'differs from'} its generator")
        else:
            path.write_text(text, encoding="utf-8")
            print(f"wrote {name} ({len(text) // 1000} kB)")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
