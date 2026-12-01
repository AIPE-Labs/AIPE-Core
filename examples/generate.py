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

import hashlib  # noqa: E402


def dab_set() -> dict:
    """Two operating points of the DAB as a set: what an optimiser scores and sizes on."""
    def member(identifier, role, weight, name, text):
        content = (HERE / "dab-10kw" / name).read_bytes()
        return {"id": identifier, "description": text, "role": role, "weight": weight,
                "document": {"uri": name, "media_type": "application/json",
                             "sha256": hashlib.sha256(content).hexdigest(), "size_bytes": len(content),
                             "role": "component-stress"}}

    return {
        "kind": "component-stress-set", "schema_version": "0.2.0", "id": "stress-set.dab-10kw",
        "description": "Synthetic example: the 10 kW DAB at rated and at half load. The weights are "
                       "arbitrary shares of operating time, chosen to exercise the format.",
        "weight_basis": "time",
        "members": [
            member("member.rated", "rated", 0.3, "component-stress.json", "10 kW, also the sizing point"),
            member("member.half-load", "partial_load", 0.7, "component-stress-half-load.json", "5 kW")]}


# In this order: the set records the checksums of the files written before it.
TARGETS = {
    "dab-10kw/component-stress.json": dab_sps.build,
    "dab-10kw/component-stress-half-load.json": lambda: dab_sps.build(5e3, "half-load"),
    "inverter-100kw/component-stress.json": three_phase_inverter.build,
    "dab-10kw/component-stress-set.json": dab_set,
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
