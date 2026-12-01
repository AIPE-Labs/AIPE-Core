"""Offline structure and cross-reference checks for Core documents.

These are contract checks. They do not prove that a measurement exists, that a model
is suitable or that a design is safe.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ._json import load, non_finite_paths
from .schemas import SUPPORTED_VERSIONS, validator, validator_from


class ValidationError(ValueError):
    """Raised by :func:`check` with every diagnostic in ``errors``."""

    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def document_kind(document: Any) -> str:
    """``"component-stress"``, ``"component-stress-set"`` or ``"engineering-state"``."""
    kind = document.get("kind") if isinstance(document, dict) else None
    return kind if kind in ("component-stress", "component-stress-set") else "engineering-state"


def validate(document: Any) -> list[str]:
    """Diagnostics for any Core document; an empty list means it conforms.

    Needs the optional ``jsonschema`` dependency (``pip install "aipe-core[validation]"``).
    """
    kind = document_kind(document)
    if kind == "component-stress":
        return validate_component_stress(document)
    if kind == "component-stress-set":
        return validate_stress_set(document)
    return validate_state(document)


def check(document: Any) -> None:
    """Raise :class:`ValidationError` unless the document conforms."""
    errors = validate(document)
    if errors:
        raise ValidationError(errors)


def _schema_errors(checker, document: Any) -> list[str]:
    return [f"{error.json_path}: {error.message}"
            for error in sorted(checker.iter_errors(document), key=lambda e: e.json_path)]


# ------------------------------------------------------------------ Engineering State


def _state_validator(state: Any, schema_dir: Path | None):
    version = state.get("schema_version") if isinstance(state, dict) else None
    if schema_dir is not None:
        directory = Path(schema_dir)
        declared = load(directory / "engineering-state.schema.json")["properties"]["schema_version"].get("const")
        # A caller-supplied directory is used for the release it holds; a state of another
        # supported release is checked against the schemas shipped for that release.
        if version == declared or version not in SUPPORTED_VERSIONS:
            return validator_from(directory, "engineering-state")
    if version not in SUPPORTED_VERSIONS:
        version = SUPPORTED_VERSIONS[-1]
    return validator("engineering-state", version)


def _walk(value: Any, path: str = "$"):
    yield path, value
    if isinstance(value, dict):
        for key, item in value.items():
            # Extension payloads belong to their namespace's independent contract.
            if key != "extensions":
                yield from _walk(item, f"{path}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _walk(item, f"{path}[{index}]")


def validate_state(state: Any, schema_dir: Path | None = None) -> list[str]:
    """Diagnostics for an Engineering State of any supported release (0.1.0 or 0.2.0)."""
    errors = _schema_errors(_state_validator(state, schema_dir), state)
    if errors:
        return errors
    errors = [f"{path}: number must be finite" for path in non_finite_paths(state)]

    stress_refs = state.get("component_stress", [])
    entities = [state, state["project"], state["converter"],
                *state["requirements"].get("operating_points", []),
                *state["requirements"].get("constraints", []),
                *state["semiconductors"], *state["magnetics"], *state["passives"],
                *state["simulation"]["runs"], *state["validation"]["checks"],
                *stress_refs, *state["evidence"]]
    seen = set()
    for entity in entities:
        identifier = entity["id"]
        if identifier in seen:
            errors.append(f"Duplicate entity id: {identifier}")
        seen.add(identifier)
    evidence = {item["id"]: item for item in state["evidence"]}
    for path, value in _walk(state):
        if not isinstance(value, dict):
            continue
        references = value.get("evidence_refs", [])
        if path.endswith(".provenance"):
            references = value["inputs"]
        for reference in references:
            if reference not in evidence:
                errors.append(f"{path}: unknown evidence reference {reference}")
            elif evidence[reference]["review_status"] == "rejected":
                errors.append(f"{path}: rejected evidence {reference}")
        # At least the enclosing domain object must trace physical quantities.
        physical = any(isinstance(item, dict) and set(item) == {"value", "unit"}
                       for item in value.values())
        if physical and not references:
            # Semiconductor ratings inherit their component's evidence_refs.
            if not path.endswith(".ratings"):
                errors.append(f"{path}: physical quantities require evidence_refs")
    for index, component in enumerate(state["semiconductors"]):
        if component.get("ratings") and not component["evidence_refs"]:
            errors.append(f"$.semiconductors[{index}]: ratings require evidence_refs")

    visiting, visited = set(), set()

    def visit(identifier: str):
        if identifier in visiting:
            errors.append(f"Cyclic evidence provenance at {identifier}")
            return
        if identifier in visited or identifier not in evidence:
            return
        visiting.add(identifier)
        for dependency in evidence[identifier]["provenance"]["inputs"]:
            visit(dependency)
        visiting.remove(identifier)
        visited.add(identifier)

    for identifier in evidence:
        visit(identifier)

    def has_kind(references: list[str], kind: str) -> bool:
        return any(reference in evidence and evidence[reference]["kind"] == kind
                   for reference in references)

    validation = state["validation"]
    physical_kinds = {"analytical", "simulation", "measurement"}
    for item in validation["checks"]:
        if (item["status"] == "pass" and item["kind"] in physical_kinds
                and not has_kind(item["evidence_refs"], item["kind"])):
            errors.append(f"{item['id']}: passing {item['kind']} check needs matching evidence")
    required_kind = {"schema_validated": "schema", "analytically_checked": "analytical",
                     "simulated": "simulation", "measured": "measurement",
                     "reviewed": "review"}.get(validation["status"])
    if required_kind and not any(item["status"] == "pass" and item["kind"] == required_kind
                                 for item in validation["checks"]):
        errors.append(f"Validation status {validation['status']} needs a passing {required_kind} check")
    if any(item["status"] == "fail" for item in validation["checks"]) and validation["status"] != "failed":
        errors.append("Failed checks require overall validation status failed")

    operating_points = {point["id"] for point in state["requirements"].get("operating_points", [])}
    runs = state["simulation"]["runs"]
    for run in runs:
        if run.get("operating_point_ref") and run["operating_point_ref"] not in operating_points:
            errors.append(f"{run['id']}: unknown operating point {run['operating_point_ref']}")
        if run["status"] == "completed" and (not run["outputs"] or not has_kind(run["evidence_refs"], "simulation")):
            errors.append(f"{run['id']}: completed simulation requires outputs and simulation evidence")
    for reference in stress_refs:
        if reference.get("operating_point_ref") and reference["operating_point_ref"] not in operating_points:
            errors.append(f"{reference['id']}: unknown operating point {reference['operating_point_ref']}")
    status = state["simulation"]["status"]
    if status == "not_run" and runs:
        errors.append("Simulation status not_run requires no runs")
    if status in {"completed", "failed", "configured"} and not any(run["status"] == status for run in runs):
        errors.append(f"Simulation status {status} requires a matching run")
    return errors


# ------------------------------------------------------------------ Component Stress

_REL = 1e-9  # relative tolerance for instants that must coincide with the period


def _columns(table: dict[str, Any], path: str, errors: list[str]) -> int | None:
    lengths = {name: len(column["values"] if isinstance(column, dict) else column)
               for name, column in table.items()}
    if len(set(lengths.values())) > 1:
        errors.append(f"{path}: columns differ in length ({lengths})")
        return None
    return next(iter(lengths.values()))


def _check_waveform(wave: dict[str, Any], period: float, path: str, errors: list[str]) -> bool:
    time, values = wave["time"]["values"], wave["value"]["values"]
    if len(time) != len(values) or len(time) < 2:
        errors.append(f"{path}: needs at least two points and one value per instant")
        return False
    ok = True
    if time[0] != 0 or abs(time[-1] - period) > _REL * period:
        errors.append(f"{path}: time must run from 0 to the timeline period {period}")
        ok = False
    if any(b < a for a, b in zip(time, time[1:])):
        errors.append(f"{path}: time must be non-decreasing")
        ok = False
    return ok


def validate_component_stress(document: Any) -> list[str]:
    """Diagnostics for a Component Stress document (release 0.2.0)."""
    errors = _schema_errors(validator("component-stress", "0.2.0"), document)
    if errors:
        return errors
    errors = [f"{path}: number must be finite" for path in non_finite_paths(document)]
    if errors:
        return errors

    timeline = document["timeline"]
    period = timeline["period"]["value"]
    periodic = timeline.get("periodic", True)
    f_sw = document["operating_point"].get("switching_frequency")
    if f_sw and abs(period * f_sw["value"] - timeline["switching_periods"]) > 1e-6 * timeline["switching_periods"]:
        errors.append("$.timeline: period times operating_point.switching_frequency differs from switching_periods")
    f_out = document["operating_point"].get("output_frequency")
    if f_out and periodic:
        cycles = period * f_out["value"]
        if cycles < 1 - 1e-6 or abs(cycles - round(cycles)) > 1e-6:
            errors.append("$.timeline: a periodic timeline must span whole periods of operating_point.output_frequency")

    seen: set[str] = set()
    # Kinds beyond switches, magnetics and capacitors get the generic slot checks only.
    for category in dict.fromkeys([*document["slots"], *document["stress"]]):
        slots, records = document["slots"].get(category, []), document["stress"].get(category, [])
        classes: dict[str, list[dict[str, Any]]] = {}
        for index, slot in enumerate(slots):
            if slot["id"] in seen:
                errors.append(f"Duplicate slot id: {slot['id']}")
            seen.add(slot["id"])
            classes.setdefault(slot["symmetry_class"], []).append(slot)
            shift = slot.get("time_shift", {"value": 0})["value"]
            if not 0 <= shift < period:
                errors.append(f"$.slots.{category}[{index}]: time_shift must be in [0, period)")
        recorded = [record["symmetry_class"] for record in records]
        for name in classes:
            if recorded.count(name) != 1:
                errors.append(f"$.stress.{category}: symmetry class {name} needs exactly one stress record,"
                              f" found {recorded.count(name)}")
        for index, record in enumerate(records):
            path = f"$.stress.{category}[{index}]"
            members = classes.get(record["symmetry_class"])
            if not members:
                errors.append(f"{path}: no slot uses symmetry class {record['symmetry_class']}")
                continue
            if category == "switches":
                _check_switch(record, period, path, errors)
            elif category == "magnetics":
                _check_magnetic(record, members, period, path, errors)
            elif category == "capacitors":
                _check_capacitor(record, period, path, errors)
    return errors


def validate_stress_set(document: Any) -> list[str]:
    """Diagnostics for a Component Stress Set; embedded member documents are checked too."""
    errors = _schema_errors(validator("component-stress-set", "0.2.0"), document)
    if errors:
        return errors
    errors = [f"{path}: number must be finite" for path in non_finite_paths(document)]
    seen: set[str] = set()
    for index, member in enumerate(document["members"]):
        if member["id"] in seen:
            errors.append(f"Duplicate member id: {member['id']}")
        seen.add(member["id"])
        if "stress" in member:
            errors += [f"$.members[{index}].stress: {error}" for error in validate_component_stress(member["stress"])]
    weights = [member["weight"] for member in document["members"] if "weight" in member]
    if weights and "weight_basis" not in document:
        errors.append("$: weight_basis is required when a member has a weight")
    if weights and sum(weights) <= 0:
        errors.append("$.members: the weights must not all be zero")
    return errors


def _check_switch(record, period, path, errors):
    conduction, switching = record["conduction"], record["switching"]
    count = _columns(conduction, f"{path}.conduction", errors)
    if count is not None:
        start, end = conduction["t_start"]["values"], conduction["t_end"]["values"]
        limit = period * (1 + _REL)
        for k in range(count):
            if not start[k] < end[k] <= limit:
                errors.append(f"{path}.conduction: interval {k} must satisfy t_start < t_end <= period")
            if k and start[k] < end[k - 1] - _REL * period:
                errors.append(f"{path}.conduction: interval {k} overlaps the previous one or is out of order")
    count = _columns(switching, f"{path}.switching", errors)
    if count is not None:
        time = switching["time"]["values"]
        if any(t > period * (1 + _REL) for t in time):
            errors.append(f"{path}.switching: event time beyond the timeline period")
        if any(b < a for a, b in zip(time, time[1:])):
            errors.append(f"{path}.switching: events must be in time order")
        top = max((abs(v) for v in switching["voltage"]["values"]), default=0.0)
        if top > record["blocking_voltage"]["value"] * (1 + 1e-9):
            errors.append(f"{path}: an event voltage exceeds blocking_voltage")


def _check_magnetic(record, members, period, path, errors):
    declared = [sorted(w["id"] for w in slot["windings"]) for slot in members]
    if any(ids != declared[0] for ids in declared):
        errors.append(f"{path}: slots of symmetry class {record['symmetry_class']} declare different windings")
    given = sorted(w["winding"] for w in record["windings"])
    if given != declared[0]:
        errors.append(f"{path}: winding currents {given} do not match the slot windings {declared[0]}")
    excitation = record["excitation"]
    if excitation["reference_winding"] not in declared[0]:
        errors.append(f"{path}.excitation: unknown reference winding {excitation['reference_winding']}")
    fluxes = [(f"{path}.excitation.flux_linkage", excitation["flux_linkage"])]
    for index, winding in enumerate(record["windings"]):
        _check_waveform(winding["current"], period, f"{path}.windings[{index}].current", errors)
        if "flux_linkage" in winding:
            fluxes.append((f"{path}.windings[{index}].flux_linkage", winding["flux_linkage"]))
    for flux_path, flux in fluxes:
        if not _check_waveform(flux, period, flux_path, errors):
            continue
        time, values = flux["time"]["values"], flux["value"]["values"]
        mean = sum(0.5 * (values[k] + values[k + 1]) * (time[k + 1] - time[k]) for k in range(len(time) - 1)) / period
        if abs(mean) > 1e-6 * max(abs(v) for v in values):
            errors.append(f"{flux_path}: mean must be zero; a bias goes in dc_bias_current")


def _check_capacitor(record, period, path, errors):
    if "current" in record:
        _check_waveform(record["current"], period, f"{path}.current", errors)
    if "current_spectrum" in record:
        _columns(record["current_spectrum"], f"{path}.current_spectrum", errors)
