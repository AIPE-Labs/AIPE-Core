"""Typed view of a Component Stress document.

The classes here are what a component-level model works with. None of them knows the
topology that produced the document: a consumer iterates over the slots and reads the
stress of each one.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any

from .waveform import Waveform, linear_average


def _value(quantity: dict[str, Any] | None) -> float | None:
    return None if quantity is None else float(quantity["value"])


def _q(value: float, unit: str) -> dict[str, Any]:
    return {"value": value, "unit": unit}


def _column(values, unit: str) -> dict[str, Any]:
    return {"unit": unit, "values": list(values)}


def _optional(**items: Any) -> dict[str, Any]:
    """The items that are present: None and empty containers are left out."""
    return {key: value for key, value in items.items() if value is not None and value != {} and value != ()}


_OPERATING_POINT_UNITS = {"input_voltage": "V", "output_voltage": "V", "output_power": "W",
                          "switching_frequency": "Hz", "ambient_temperature": "K",
                          "output_frequency": "Hz", "displacement_angle": "rad"}


@dataclass(frozen=True)
class OperatingPoint:
    """Operating point in SI units; absent quantities are ``None``."""

    id: str
    input_voltage: float | None = None
    output_voltage: float | None = None
    output_power: float | None = None
    switching_frequency: float | None = None
    ambient_temperature: float | None = None
    output_frequency: float | None = None
    output_phase_count: int | None = None
    displacement_angle: float | None = None
    description: str | None = None
    evidence_refs: tuple[str, ...] = ()
    extensions: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "OperatingPoint":
        return cls(
            id=data["id"],
            output_phase_count=data.get("output_phase_count"),
            description=data.get("description"),
            evidence_refs=tuple(data.get("evidence_refs", ())),
            extensions=data.get("extensions", {}),
            **{name: _value(data.get(name)) for name in _OPERATING_POINT_UNITS},
        )

    def to_dict(self) -> dict[str, Any]:
        result = _optional(id=self.id, description=self.description)
        for name, unit in _OPERATING_POINT_UNITS.items():
            if getattr(self, name) is not None:
                result[name] = _q(getattr(self, name), unit)
                if name == "output_frequency" and self.output_phase_count is not None:
                    result["output_phase_count"] = self.output_phase_count
        if self.output_phase_count is not None:
            result.setdefault("output_phase_count", self.output_phase_count)
        result["evidence_refs"] = list(self.evidence_refs)
        return {**result, **_optional(extensions=self.extensions)}


@dataclass(frozen=True)
class Provenance:
    """How a stress record was obtained."""

    method: str
    fidelity: str
    producer_id: str
    producer_version: str
    model: str | None = None
    assumptions: tuple[str, ...] = ()
    producer_name: str | None = None
    artifacts: tuple[dict[str, Any], ...] = ()
    created_at: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Provenance":
        return cls(data["method"], data["fidelity"], data["producer"]["id"], data["producer"]["version"],
                   data.get("model"), tuple(data.get("assumptions", ())), data["producer"].get("name"),
                   tuple(data.get("artifacts", ())), data.get("created_at"))

    def to_dict(self) -> dict[str, Any]:
        producer = _optional(id=self.producer_id, name=self.producer_name, version=self.producer_version)
        return {"method": self.method, "fidelity": self.fidelity, "producer": producer,
                **_optional(model=self.model, assumptions=list(self.assumptions) or None,
                            artifacts=list(self.artifacts) or None, created_at=self.created_at)}


def _record_head(record) -> dict[str, Any]:
    return _optional(symmetry_class=record.symmetry_class, description=record.description)


def _record_tail(record) -> dict[str, Any]:
    own = None if record.inherits_provenance else record.provenance.to_dict()
    return _optional(provenance=own, extensions=record.extensions)


def _record_extras(data: dict[str, Any]) -> dict[str, Any]:
    return {"description": data.get("description"), "extensions": data.get("extensions", {}),
            "inherits_provenance": "provenance" not in data}


@dataclass(frozen=True)
class ConductionInterval:
    """Current through a switch position, linear from ``i_start`` to ``i_end`` (A, positive forward)."""

    t_start: float
    t_end: float
    i_start: float
    i_end: float
    gate: str = "on"

    @property
    def duration(self) -> float:
        return self.t_end - self.t_start


@dataclass(frozen=True)
class SwitchingEvent:
    """One switching event of a switch position."""

    time: float
    kind: str  # turn_on, turn_off or reverse_recovery
    voltage: float
    current: float
    commutation: str  # hard, soft or unknown


@dataclass(frozen=True)
class SwitchStress:
    """Conduction and switching stress of one switch position over the timeline period."""

    symmetry_class: str
    period: float
    blocking_voltage: float
    intervals: tuple[ConductionInterval, ...]
    events: tuple[SwitchingEvent, ...]
    commutation_basis: str
    provenance: Provenance
    description: str | None = None
    extensions: dict[str, Any] = field(default_factory=dict)
    inherits_provenance: bool = True  # False when the record carries its own provenance

    @classmethod
    def from_dict(cls, data: dict[str, Any], period: float, provenance: Provenance) -> "SwitchStress":
        c, s = data["conduction"], data["switching"]
        count = len(c["t_start"]["values"])
        gate = c.get("gate", ["on"] * count)
        intervals = tuple(
            ConductionInterval(float(c["t_start"]["values"][k]), float(c["t_end"]["values"][k]),
                               float(c["i_start"]["values"][k]), float(c["i_end"]["values"][k]), gate[k])
            for k in range(count))
        events = tuple(
            SwitchingEvent(float(s["time"]["values"][k]), s["kind"][k], float(s["voltage"]["values"][k]),
                           float(s["current"]["values"][k]), s["commutation"][k])
            for k in range(len(s["time"]["values"])))
        if "provenance" in data:
            provenance = Provenance.from_dict(data["provenance"])
        return cls(data["symmetry_class"], period, float(data["blocking_voltage"]["value"]),
                   intervals, events, data["commutation_basis"], provenance, **_record_extras(data))

    def to_dict(self) -> dict[str, Any]:
        x, e = self.intervals, self.events
        conduction = {"t_start": _column((i.t_start for i in x), "s"), "t_end": _column((i.t_end for i in x), "s"),
                      "i_start": _column((i.i_start for i in x), "A"), "i_end": _column((i.i_end for i in x), "A")}
        if any(i.gate != "on" for i in x):
            conduction["gate"] = [i.gate for i in x]
        return {**_record_head(self), "blocking_voltage": _q(self.blocking_voltage, "V"),
                "conduction": conduction,
                "switching": {"time": _column((v.time for v in e), "s"), "kind": [v.kind for v in e],
                              "voltage": _column((v.voltage for v in e), "V"),
                              "current": _column((v.current for v in e), "A"),
                              "commutation": [v.commutation for v in e]},
                "commutation_basis": self.commutation_basis, **_record_tail(self)}

    # ---- conduction

    def current_rms(self) -> float:
        total = sum(x.duration * (x.i_start ** 2 + x.i_start * x.i_end + x.i_end ** 2) / 3.0 for x in self.intervals)
        return math.sqrt(total / self.period)

    def current_avg(self) -> float:
        return sum(x.duration * 0.5 * (x.i_start + x.i_end) for x in self.intervals) / self.period

    def current_peak_forward(self) -> float:
        return max((max(x.i_start, x.i_end) for x in self.intervals), default=0.0)

    def current_peak_reverse(self) -> float:
        return min((min(x.i_start, x.i_end) for x in self.intervals), default=0.0)

    def conduction_fraction(self) -> float:
        return sum(x.duration for x in self.intervals) / self.period

    def conduction_energy(self, power: Callable[[float, str], float],
                          t0: float = 0.0, t1: float | None = None) -> float:
        """Energy in J dissipated between ``t0`` and ``t1`` for an instantaneous loss ``power(current, gate)``.

        ``power`` returns W for a current in A and the gate state ``"on"`` or ``"off"``; a
        temperature dependence is the caller's closure. Three-point Gauss quadrature per
        interval: exact for a loss polynomial in current up to degree 5.
        """
        t1 = self.period if t1 is None else t1
        energy = 0.0
        for x in self.intervals:
            a, b = max(x.t_start, t0), min(x.t_end, t1)
            if b <= a:
                continue
            slope = (x.i_end - x.i_start) / x.duration
            ia, ib = x.i_start + slope * (a - x.t_start), x.i_start + slope * (b - x.t_start)
            energy += (b - a) * linear_average(lambda i, gate=x.gate: power(i, gate), ia, ib)
        return energy

    def conduction_loss(self, power: Callable[[float, str], float]) -> float:
        """Mean conduction loss in W over the period; see :meth:`conduction_energy`."""
        return self.conduction_energy(power) / self.period

    # ---- switching

    def events_of(self, kind: str | None = None, commutation: str | None = None) -> tuple[SwitchingEvent, ...]:
        return tuple(e for e in self.events
                     if (kind is None or e.kind == kind) and (commutation is None or e.commutation == commutation))

    def event_rate(self, kind: str | None = None, commutation: str | None = None) -> float:
        """Events per second."""
        return len(self.events_of(kind, commutation)) / self.period

    def switching_energy(self, energy: Callable[[SwitchingEvent], float],
                         t0: float = 0.0, t1: float | None = None) -> float:
        """Sum in J of ``energy(event)`` over the events with ``t0 <= time < t1``."""
        t1 = self.period if t1 is None else t1
        last = t1 >= self.period
        return sum(energy(e) for e in self.events if t0 <= e.time < t1 or (last and e.time == t1))

    def switching_loss(self, energy: Callable[[SwitchingEvent], float]) -> float:
        """Mean switching loss in W over the period for an event energy in J."""
        return self.switching_energy(energy) / self.period

    # ---- derived views

    def loss_profile(self, windows: int, power: Callable[[float, str], float],
                     energy: Callable[[SwitchingEvent], float]) -> list[float]:
        """Mean total loss in W in each of ``windows`` equal parts of the period, in time order.

        This is the input of a thermal model that resolves the junction-temperature ripple
        at the fundamental frequency. With one window it equals the mean loss.
        """
        width = self.period / windows
        return [(self.conduction_energy(power, k * width, (k + 1) * width)
                 + self.switching_energy(energy, k * width, (k + 1) * width)) / width
                for k in range(windows)]

    def event_histogram(self, bins: int = 10) -> list[dict[str, Any]]:
        """Events counted by kind, commutation and absolute current; the time order is dropped.

        A reduced view for reports and screening. Mean switching loss computed from it is
        approximate (current is binned) and nothing that depends on time can be derived.
        """
        top = max((abs(e.current) for e in self.events), default=0.0) or 1.0
        counts: dict[tuple[str, str, int], int] = {}
        for e in self.events:
            index = min(bins - 1, int(abs(e.current) / top * bins))
            counts[(e.kind, e.commutation, index)] = counts.get((e.kind, e.commutation, index), 0) + 1
        return [{"kind": kind, "commutation": commutation,
                 "current_abs_from_A": index * top / bins, "current_abs_to_A": (index + 1) * top / bins,
                 "events_per_second": count / self.period}
                for (kind, commutation, index), count in sorted(counts.items())]

    def shifted(self, delay: float) -> "SwitchStress":
        """The stress seen by a class member whose slot has ``time_shift = delay``."""
        period = self.period
        delay = delay % period
        if delay == 0.0:
            return self
        intervals = []
        for x in self.intervals:
            start, end = x.t_start + delay, x.t_end + delay
            if end <= period:
                intervals.append(ConductionInterval(start, end, x.i_start, x.i_end, x.gate))
            elif start >= period:
                intervals.append(ConductionInterval(start - period, end - period, x.i_start, x.i_end, x.gate))
            else:
                middle = x.i_start + (x.i_end - x.i_start) * (period - start) / x.duration
                intervals.append(ConductionInterval(start, period, x.i_start, middle, x.gate))
                intervals.append(ConductionInterval(0.0, end - period, middle, x.i_end, x.gate))
        events = [SwitchingEvent((e.time + delay) % period, e.kind, e.voltage, e.current, e.commutation)
                  for e in self.events]
        return SwitchStress(self.symmetry_class, period, self.blocking_voltage,
                            tuple(sorted(intervals, key=lambda x: x.t_start)),
                            tuple(sorted(events, key=lambda e: e.time)), self.commutation_basis, self.provenance,
                            self.description, self.extensions, self.inherits_provenance)


@dataclass(frozen=True)
class MagneticStress:
    """Winding currents and core excitation of one magnetic component."""

    symmetry_class: str
    period: float
    winding_currents: dict[str, Waveform]
    reference_winding: str
    flux_linkage: Waveform
    dc_bias_current: float
    provenance: Provenance
    winding_flux_linkages: dict[str, Waveform] = field(default_factory=dict)  # only where a producer gives them
    description: str | None = None
    extensions: dict[str, Any] = field(default_factory=dict)
    inherits_provenance: bool = True

    @classmethod
    def from_dict(cls, data: dict[str, Any], period: float, provenance: Provenance) -> "MagneticStress":
        if "provenance" in data:
            provenance = Provenance.from_dict(data["provenance"])
        excitation = data["excitation"]
        return cls(data["symmetry_class"], period,
                   {w["winding"]: Waveform.from_dict(w["current"]) for w in data["windings"]},
                   excitation["reference_winding"], Waveform.from_dict(excitation["flux_linkage"]),
                   float(excitation["dc_bias_current"]["value"]), provenance,
                   {w["winding"]: Waveform.from_dict(w["flux_linkage"]) for w in data["windings"]
                    if "flux_linkage" in w}, **_record_extras(data))

    def to_dict(self) -> dict[str, Any]:
        windings = []
        for name, current in self.winding_currents.items():
            flux = self.winding_flux_linkages.get(name)
            windings.append({"winding": name, "current": current.to_dict(),
                             **({"flux_linkage": flux.to_dict()} if flux else {})})
        return {**_record_head(self), "windings": windings,
                "excitation": {"reference_winding": self.reference_winding,
                               "flux_linkage": self.flux_linkage.to_dict(),
                               "dc_bias_current": _q(self.dc_bias_current, "A")},
                **_record_tail(self)}

    def volt_seconds_peak_to_peak(self) -> float:
        """Peak-to-peak flux linkage of the reference winding in V*s; B_pp = this / (N A_e)."""
        return self.flux_linkage.peak_to_peak()

    def shifted(self, delay: float) -> "MagneticStress":
        return MagneticStress(self.symmetry_class, self.period,
                              {k: w.shifted(delay) for k, w in self.winding_currents.items()},
                              self.reference_winding, self.flux_linkage.shifted(delay),
                              self.dc_bias_current, self.provenance,
                              {k: w.shifted(delay) for k, w in self.winding_flux_linkages.items()},
                              self.description, self.extensions, self.inherits_provenance)


@dataclass(frozen=True)
class CapacitorStress:
    """Current and voltage stress of one capacitor (or capacitor bank) position."""

    symmetry_class: str
    period: float
    voltage_dc: float
    current: Waveform | None
    spectrum: tuple[tuple[float, float], ...]  # (frequency in Hz, rms current in A) when given
    voltage_ripple_peak_to_peak: float | None
    provenance: Provenance
    description: str | None = None
    extensions: dict[str, Any] = field(default_factory=dict)
    inherits_provenance: bool = True

    @classmethod
    def from_dict(cls, data: dict[str, Any], period: float, provenance: Provenance) -> "CapacitorStress":
        if "provenance" in data:
            provenance = Provenance.from_dict(data["provenance"])
        spectrum = data.get("current_spectrum")
        return cls(data["symmetry_class"], period, float(data["voltage"]["dc"]["value"]),
                   Waveform.from_dict(data["current"]) if "current" in data else None,
                   tuple(zip(spectrum["frequency"]["values"], spectrum["rms"]["values"])) if spectrum else (),
                   _value(data["voltage"].get("ripple_peak_to_peak")), provenance, **_record_extras(data))

    def to_dict(self) -> dict[str, Any]:
        result = _record_head(self)
        if self.current is not None:
            result["current"] = self.current.to_dict()
        if self.spectrum:
            result["current_spectrum"] = {"frequency": _column((f for f, _ in self.spectrum), "Hz"),
                                          "rms": _column((rms for _, rms in self.spectrum), "A")}
        result["voltage"] = {"dc": _q(self.voltage_dc, "V")}
        if self.voltage_ripple_peak_to_peak is not None:
            result["voltage"]["ripple_peak_to_peak"] = _q(self.voltage_ripple_peak_to_peak, "V")
        return {**result, **_record_tail(self)}

    def current_rms(self) -> float:
        if self.current is not None:
            return self.current.rms()
        return math.sqrt(sum(rms * rms for _, rms in self.spectrum))

    def current_spectrum(self, max_order: int) -> list[tuple[float, float]]:
        """``(frequency, rms)`` pairs: the stored spectrum, or harmonics 1..max_order of the waveform."""
        if self.current is None:
            return list(self.spectrum)
        return [(f, rms) for f, rms, _ in self.current.harmonics(range(1, max_order + 1))]

    def charge_ripple(self) -> float | None:
        """Peak-to-peak charge swing in C; the voltage ripple of a capacitance C is this / C."""
        return None if self.current is None else self.current.integral_peak_to_peak()

    def shifted(self, delay: float) -> "CapacitorStress":
        return CapacitorStress(self.symmetry_class, self.period, self.voltage_dc,
                               None if self.current is None else self.current.shifted(delay),
                               self.spectrum, self.voltage_ripple_peak_to_peak, self.provenance,
                               self.description, self.extensions, self.inherits_provenance)


@dataclass(frozen=True)
class Winding:
    id: str
    relative_turns: float | None = None
    description: str | None = None


@dataclass(frozen=True)
class Slot:
    """One component position declared by the topology."""

    id: str
    category: str  # "switch", "magnetic" or "capacitor"
    symmetry_class: str
    time_shift: float = 0.0
    group: str | None = None
    description: str | None = None
    kind: str | None = None  # magnetic slots: inductor, transformer, coupled_inductor, other
    windings: tuple[Winding, ...] = ()
    inductance: float | None = None  # magnetic slots: value assumed by the circuit model, H
    leakage_inductance: float | None = None
    capacitance: float | None = None  # capacitor slots: value assumed by the circuit model, F
    extensions: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any], category: str) -> "Slot":
        return cls(data["id"], category, data["symmetry_class"], _value(data.get("time_shift")) or 0.0,
                   data.get("group"), data.get("description"), data.get("kind"),
                   tuple(Winding(w["id"], _value(w.get("relative_turns")), w.get("description"))
                         for w in data.get("windings", ())),
                   _value(data.get("inductance")), _value(data.get("leakage_inductance")),
                   _value(data.get("capacitance")), data.get("extensions", {}))

    def to_dict(self) -> dict[str, Any]:
        result = _optional(id=self.id, description=self.description, group=self.group,
                           symmetry_class=self.symmetry_class)
        if self.time_shift:
            result["time_shift"] = _q(self.time_shift, "s")
        if self.category == "magnetic":
            result["kind"] = self.kind
            if self.inductance is not None:
                result["inductance"] = _q(self.inductance, "H")
            if self.leakage_inductance is not None:
                result["leakage_inductance"] = _q(self.leakage_inductance, "H")
            result["windings"] = [
                {**_optional(id=w.id, description=w.description),
                 **({"relative_turns": _q(w.relative_turns, "1")} if w.relative_turns is not None else {})}
                for w in self.windings]
        if self.capacitance is not None:
            result["capacitance"] = _q(self.capacitance, "F")
        return {**result, **_optional(extensions=self.extensions)}


@dataclass(frozen=True)
class ComponentStress:
    """A validated Component Stress document as typed objects.

    Build it with :meth:`from_dict` after ``aipe_core.validate`` reported no error (or use
    ``aipe_core.load_component_stress``, which does both).
    """

    id: str
    topology: str
    operating_point: OperatingPoint
    provenance: Provenance
    period: float
    switching_periods: int
    periodic: bool
    switch_slots: tuple[Slot, ...]
    magnetic_slots: tuple[Slot, ...]
    capacitor_slots: tuple[Slot, ...]
    switch_classes: dict[str, SwitchStress] = field(repr=False)
    magnetic_classes: dict[str, MagneticStress] = field(repr=False)
    capacitor_classes: dict[str, CapacitorStress] = field(repr=False)
    # Slot kinds this release does not define, as raw dictionaries: {"kind": {"slots": [...], "stress": [...]}}
    other_kinds: dict[str, dict[str, list[dict[str, Any]]]] = field(default_factory=dict, repr=False)
    description: str | None = None
    extensions: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, document: dict[str, Any]) -> "ComponentStress":
        period = float(document["timeline"]["period"]["value"])
        provenance = Provenance.from_dict(document["provenance"])
        slots, stress = document["slots"], document["stress"]
        return cls(
            id=document["id"], topology=document["topology"],
            operating_point=OperatingPoint.from_dict(document["operating_point"]),
            provenance=provenance, period=period,
            switching_periods=document["timeline"]["switching_periods"],
            periodic=document["timeline"].get("periodic", True),
            switch_slots=tuple(Slot.from_dict(s, "switch") for s in slots["switches"]),
            magnetic_slots=tuple(Slot.from_dict(s, "magnetic") for s in slots["magnetics"]),
            capacitor_slots=tuple(Slot.from_dict(s, "capacitor") for s in slots["capacitors"]),
            switch_classes={s["symmetry_class"]: SwitchStress.from_dict(s, period, provenance)
                            for s in stress["switches"]},
            magnetic_classes={s["symmetry_class"]: MagneticStress.from_dict(s, period, provenance)
                              for s in stress["magnetics"]},
            capacitor_classes={s["symmetry_class"]: CapacitorStress.from_dict(s, period, provenance)
                               for s in stress["capacitors"]},
            other_kinds={kind: {"slots": slots.get(kind, []), "stress": stress.get(kind, [])}
                         for kind in dict.fromkeys([*slots, *stress])
                         if kind not in ("switches", "magnetics", "capacitors")},
            description=document.get("description"), extensions=document.get("extensions", {}),
        )

    def to_dict(self) -> dict[str, Any]:
        """The document form. ``ComponentStress.from_dict(x.to_dict())`` equals ``x``.

        For a document read with ``from_dict``, ``to_dict`` returns it again except for three
        normalisations: a ``time_shift`` of zero, a ``gate`` column that is ``on`` throughout
        and ``periodic: true`` are left out (they are the defaults), and numbers are floats.
        """
        timeline: dict[str, Any] = {"period": _q(self.period, "s"), "switching_periods": self.switching_periods}
        if not self.periodic:
            timeline["periodic"] = False
        slots = {"switches": [s.to_dict() for s in self.switch_slots],
                 "magnetics": [s.to_dict() for s in self.magnetic_slots],
                 "capacitors": [s.to_dict() for s in self.capacitor_slots]}
        stress = {"switches": [s.to_dict() for s in self.switch_classes.values()],
                  "magnetics": [s.to_dict() for s in self.magnetic_classes.values()],
                  "capacitors": [s.to_dict() for s in self.capacitor_classes.values()]}
        for kind, content in self.other_kinds.items():
            if content.get("slots"):
                slots[kind] = content["slots"]
            if content.get("stress"):
                stress[kind] = content["stress"]
        return {"kind": "component-stress", "schema_version": "0.2.0",
                **_optional(id=self.id, description=self.description), "topology": self.topology,
                "operating_point": self.operating_point.to_dict(), "provenance": self.provenance.to_dict(),
                "timeline": timeline, "slots": slots, "stress": stress, **_optional(extensions=self.extensions)}

    def switches(self) -> Iterator[tuple[Slot, SwitchStress]]:
        """Every switch position with the stress it sees (its class stress, time-shifted)."""
        for slot in self.switch_slots:
            yield slot, self.switch_classes[slot.symmetry_class].shifted(slot.time_shift)

    def magnetics(self) -> Iterator[tuple[Slot, MagneticStress]]:
        for slot in self.magnetic_slots:
            yield slot, self.magnetic_classes[slot.symmetry_class].shifted(slot.time_shift)

    def capacitors(self) -> Iterator[tuple[Slot, CapacitorStress]]:
        for slot in self.capacitor_slots:
            yield slot, self.capacitor_classes[slot.symmetry_class].shifted(slot.time_shift)

    def members(self, symmetry_class: str) -> tuple[Slot, ...]:
        """The slots that share one stress record."""
        return tuple(s for s in (*self.switch_slots, *self.magnetic_slots, *self.capacitor_slots)
                     if s.symmetry_class == symmetry_class)


@dataclass(frozen=True)
class StressSetMember:
    id: str
    role: str
    stress: ComponentStress
    weight: float | None = None
    description: str | None = None
    document: dict[str, Any] | None = None  # artifact of the member's file; None means embedded when written
    extensions: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class StressSet:
    """Component Stress of one design at several operating points, in the producer's order.

    An optimiser builds it in memory from typed members; ``from_dict`` reads the document
    form. Sizing uses :meth:`worst`, scoring uses :meth:`weighted_mean`.
    """

    id: str
    members: tuple[StressSetMember, ...]
    weight_basis: str | None = None
    description: str | None = None
    extensions: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, document: dict[str, Any],
                  resolve: Callable[[dict[str, Any]], dict[str, Any]] | None = None) -> "StressSet":
        """``resolve`` turns a member's ``document`` artifact into a Component Stress dictionary."""
        members = []
        for member in document["members"]:
            if "stress" in member:
                raw = member["stress"]
            elif resolve is None:
                raise ValueError(f"Member {member['id']} is a reference; pass resolve= or use load_stress_set")
            else:
                raw = resolve(member["document"])
            members.append(StressSetMember(member["id"], member["role"], ComponentStress.from_dict(raw),
                                           member.get("weight"), member.get("description"),
                                           member.get("document"), member.get("extensions", {})))
        return cls(document["id"], tuple(members), document.get("weight_basis"),
                   document.get("description"), document.get("extensions", {}))

    def to_dict(self) -> dict[str, Any]:
        """The document form. A member with a ``document`` artifact is written as that
        reference (write its file separately); a member without one is embedded."""
        members = []
        for m in self.members:
            content = {"document": m.document} if m.document else {"stress": m.stress.to_dict()}
            members.append({**_optional(id=m.id, description=m.description), "role": m.role,
                            **_optional(weight=m.weight), **content, **_optional(extensions=m.extensions)})
        return {"kind": "component-stress-set", "schema_version": "0.2.0",
                **_optional(id=self.id, description=self.description, weight_basis=self.weight_basis),
                "members": members, **_optional(extensions=self.extensions)}

    def member(self, role: str) -> StressSetMember:
        """The first member with this role."""
        return next(m for m in self.members if m.role == role)

    def weighted_mean(self, value: Callable[[ComponentStress], float]) -> float:
        """Mean of ``value(stress)`` over the members that have a weight."""
        weighted = [(m.weight, value(m.stress)) for m in self.members if m.weight]
        total = sum(weight for weight, _ in weighted)
        if total <= 0:
            raise ValueError("No member of the set has a positive weight")
        return sum(weight * result for weight, result in weighted) / total

    def worst(self, value: Callable[[ComponentStress], float]) -> tuple[StressSetMember, float]:
        """The member with the largest ``value(stress)`` and that value, over all members."""
        return max(((m, value(m.stress)) for m in self.members), key=lambda pair: pair[1])
