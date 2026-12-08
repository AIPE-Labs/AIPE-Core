"""Check aipe.yaml with the AIPE-Registry validator, inside the Registry's own index.

    python scripts/check_manifest.py PATH/TO/AIPE-Registry

Core's manifest names other capabilities (``tasks[].next``), so it cannot be validated
alone. This runs the Registry's ``scripts/validate.py`` on Core's manifest together with
the Registry's snapshots of every other capability and fails on any error reported for
``aipe.core``, or for another capability because of Core's contract line. Errors about
files missing next to the other snapshots are expected (a snapshot has no checkout) and
are not reported.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORE_CODES = {"dependency_conflict", "unserved_contract_line"}  # caused by what Core declares


def main() -> int:
    registry = Path(sys.argv[1]).resolve()
    others = sorted(p for p in (registry / "sources" / "snapshots").glob("*.yaml") if p.name != "aipe.core.yaml")
    command = [sys.executable, str(registry / "scripts" / "validate.py"), str(ROOT / "aipe.yaml"), *map(str, others)]
    result = subprocess.run(command, capture_output=True, text=True)
    try:
        report = json.loads(result.stdout)
    except json.JSONDecodeError:
        print(result.stdout, result.stderr, sep="\n")
        return 1
    ours = [d for d in report["diagnostics"] if d["severity"] == "error"
            and (d["id"] == "aipe.core" or (d["code"] in CORE_CODES and "aipe.core" in d["message"]))]
    for diagnostic in ours:
        print(f"{diagnostic['id']}: {diagnostic['code']}: {diagnostic['message']}")
    print(f"{'FAIL' if ours else 'PASS'} aipe.yaml among {report['manifest_count']} manifests of the Registry index"
          f" ({len(ours)} error(s) concerning aipe.core)")
    return int(bool(ours))


if __name__ == "__main__":
    raise SystemExit(main())
