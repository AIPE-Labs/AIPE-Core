"""Migration of Engineering State documents between Core releases."""

from __future__ import annotations

import copy
from typing import Any

from .schemas import CURRENT_VERSION


def migrate_state(state: dict[str, Any], to: str = CURRENT_VERSION) -> dict[str, Any]:
    """Return a copy of an Engineering State upgraded to release ``to``.

    0.1.0 to 0.2.0 only changes ``schema_version``: every 0.1.0 field keeps its name,
    unit and meaning in 0.2.0. The input is not modified. Downgrades are refused.
    """
    version = state.get("schema_version")
    if to != "0.2.0":
        raise ValueError(f"Cannot migrate to {to!r}; only 0.2.0 is a migration target")
    if version not in ("0.1.0", "0.2.0"):
        raise ValueError(f"Cannot migrate an Engineering State of version {version!r}")
    migrated = copy.deepcopy(state)
    migrated["schema_version"] = to
    return migrated
