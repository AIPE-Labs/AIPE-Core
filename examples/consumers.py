"""Four small component-level models that work from Core objects alone.

They are the acceptance test of the Component Stress contract: none of them reads
``topology`` or knows which converter produced the document, and the same code runs on
the DAB and on the inverter example. Run from the repository root:

    python examples/consumers.py examples/dab-10kw/component-stress.json

The component parameters are arbitrary round numbers chosen to exercise the code. They
are not datasheet values and the printed losses are not predictions for any real part.
"""

from __future__ import annotations

import math
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from aipe_core import (  # noqa: E402
    CapacitorStress,
    MagneticStress,
    Slot,
    SwitchingEvent,
    SwitchStress,
    load_component_stress,
)


# ---------------------------------------------------------------- device loss


@dataclass(frozen=True)
class ToySwitch:
    """Unipolar switch with a body diode: resistive channel, diode when the gate is off."""

    r_on_298: float  # Ohm at 298.15 K
    r_on_slope: float  # relative increase per K
    diode_v0: float  # V
    diode_r: float  # Ohm
    e_on_ref: float  # J at (v_ref, i_ref), hard turn-on
    e_off_ref: float  # J at (v_ref, i_ref), hard turn-off
    e_rr_ref: float  # J at (v_ref, i_ref), reverse recovery
    v_ref: float
    i_ref: float

    def conduction_power(self, tj: float):
        r_on = self.r_on_298 * (1 + self.r_on_slope * (tj - 298.15))

        def power(current: float, gate: str) -> float:
            if gate == "on" or current >= 0:
                return r_on * current * current  # the channel conducts in both directions
            return (self.diode_v0 + self.diode_r * -current) * -current

        return power

    def event_energy(self, tj: float):
        scale_t = 1 + 0.002 * (tj - 298.15)
        reference = {"turn_on": self.e_on_ref, "turn_off": self.e_off_ref, "reverse_recovery": self.e_rr_ref}

        def energy(event: SwitchingEvent) -> float:
            if event.commutation == "soft":
                return 0.0
            # "unknown" is counted as hard: the conservative reading
            return reference[event.kind] * scale_t * event.voltage / self.v_ref * abs(event.current) / self.i_ref

        return energy


def device_loss(stress: SwitchStress, device: ToySwitch, tj: float) -> dict[str, float]:
    """Mean conduction and switching loss in W of one switch position at junction temperature ``tj`` (K)."""
    conduction = stress.conduction_loss(device.conduction_power(tj))
    switching = stress.switching_loss(device.event_energy(tj))
    return {"conduction_W": conduction, "switching_W": switching, "total_W": conduction + switching}


# ---------------------------------------------------------------- thermal


def junction_temperature(stress: SwitchStress, device: ToySwitch, *, case: float, r_th: float,
                         tau: float, windows: int = 48) -> dict[str, float]:
    """Electro-thermal fixed point of one position and its temperature ripple over the timeline.

    ``r_th`` (K/W) and ``tau`` (s) are a single junction-to-case RC stage. The mean
    temperature solves Tj = case + r_th * loss(Tj); the ripple is the periodic response
    of the RC stage to the loss profile, which needs the time order of the stress.
    """
    tj = case
    for _ in range(50):
        new = case + r_th * device_loss(stress, device, tj)["total_W"]
        if abs(new - tj) < 1e-6:
            break
        tj = new
    profile = stress.loss_profile(windows, device.conduction_power(tj), device.event_energy(tj))
    decay = math.exp(-stress.period / windows / tau)

    def march(rise: float) -> list[float]:
        trace = []
        for power in profile:
            rise = rise * decay + r_th * power * (1 - decay)
            trace.append(rise)
        return trace

    # periodic steady state of the linear RC stage: start = end of one pass
    trace = march(march(0.0)[-1] / (1 - decay ** windows))
    return {"tj_mean_K": tj, "loss_W": sum(profile) / windows, "tj_ripple_K": max(trace) - min(trace)}


# ---------------------------------------------------------------- magnetics


@dataclass(frozen=True)
class ToyCore:
    turns: float  # of the reference winding
    area: float  # m^2
    volume: float  # m^3
    k: float  # Steinmetz coefficient, W/m^3 with B in T and f in Hz
    alpha: float
    beta: float
    r_dc: float  # Ohm per winding with relative_turns 1; scaled with turns squared


def magnetic_loss(slot: Slot, stress: MagneticStress, core: ToyCore) -> dict[str, float]:
    """Flux swing, improved generalised Steinmetz core loss and winding loss of one component."""
    flux = stress.flux_linkage
    b_pp = flux.peak_to_peak() / (core.turns * core.area)
    inductance = slot.inductance or 0.0
    b_peak = (flux.peak() + inductance * abs(stress.dc_bias_current)) / (core.turns * core.area)
    # iGSE with the global swing: P = k_i / T * integral |dB/dt|^alpha * B_pp^(beta - alpha) dt
    theta = [2 * math.pi * (n + 0.5) / 400 for n in range(400)]
    k_i = core.k / ((2 * math.pi) ** (core.alpha - 1)
                    * sum(abs(math.cos(x)) ** core.alpha * 2 ** (core.beta - core.alpha) for x in theta)
                    * 2 * math.pi / 400)
    integral = 0.0
    for k in range(len(flux.time) - 1):
        dt = flux.time[k + 1] - flux.time[k]
        if dt > 0:
            slope = abs(flux.values[k + 1] - flux.values[k]) / dt / (core.turns * core.area)
            integral += slope ** core.alpha * dt
    core_loss = k_i * b_pp ** (core.beta - core.alpha) * integral / stress.period * core.volume
    winding_loss = 0.0
    for winding in slot.windings:
        turns = winding.relative_turns or 1.0
        winding_loss += core.r_dc * turns ** 2 * stress.winding_currents[winding.id].rms() ** 2
    return {"b_pp_T": b_pp, "b_peak_T": b_peak, "core_W": core_loss, "winding_W": winding_loss}


# ---------------------------------------------------------------- capacitor


def capacitor_stress(stress: CapacitorStress, *, capacitance: float, esr: float) -> dict[str, float]:
    """RMS current, ESR loss and voltage ripple of one capacitor position."""
    rms = stress.current_rms()
    charge = stress.charge_ripple()
    strongest = max(stress.current_spectrum(1200), key=lambda item: item[1])
    return {"current_rms_A": rms, "esr_loss_W": esr * rms * rms,
            "voltage_ripple_pp_V": float("nan") if charge is None else charge / capacitance,
            "strongest_component_Hz": strongest[0], "strongest_component_rms_A": strongest[1]}


# ---------------------------------------------------------------- demonstration

# Parameters per document id. The caller chooses parts; the models above never see the id.
PARTS = {
    "stress.dab-10kw-nominal": {
        "switch": ToySwitch(0.040, 0.004, 1.5, 0.03, 300e-6, 100e-6, 30e-6, 800.0, 20.0),
        "thermal": {"case": 353.15, "r_th": 0.6, "tau": 0.05},
        "core": ToyCore(20, 4e-4, 8e-5, 2.0, 1.4, 2.5, 0.01),
        "capacitor": {"capacitance": 40e-6, "esr": 0.005}},
    "stress.inverter-100kw-nominal": {
        "switch": ToySwitch(0.005, 0.004, 1.5, 0.003, 12e-3, 6e-3, 1e-3, 600.0, 400.0),
        "thermal": {"case": 353.15, "r_th": 0.10, "tau": 0.05},
        "core": ToyCore(30, 3e-3, 1.2e-3, 2.0, 1.4, 2.5, 0.001),
        "capacitor": {"capacitance": 1.5e-3, "esr": 0.002}},
}
PARTS["stress.dab-10kw-half-load"] = PARTS["stress.dab-10kw-nominal"]  # same design, other operating point


def report(path: str) -> dict[str, dict[str, float]]:
    document = load_component_stress(path)
    parts = PARTS[document.id]
    results: dict[str, dict[str, float]] = {}
    for slot, stress in document.switches():
        results[slot.id] = {**device_loss(stress, parts["switch"], 398.15),
                            **junction_temperature(stress, parts["switch"], **parts["thermal"])}
    for slot, stress in document.magnetics():
        results[slot.id] = magnetic_loss(slot, stress, parts["core"])
    for slot, stress in document.capacitors():
        results[slot.id] = capacitor_stress(stress, **parts["capacitor"])
    return results


def main() -> int:
    for path in sys.argv[1:]:
        print(path)
        for name, values in report(path).items():
            print(f"  {name}: " + ", ".join(f"{key}={value:.4g}" for key, value in values.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
