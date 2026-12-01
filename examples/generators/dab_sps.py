"""Component Stress of the 10 kW dual-active-bridge example (lossless single phase shift).

A fixture for the contract. The closed forms are the classical lossless SPS analysis
that AIPE-Electrical-Design implements in ``aipe_electrical.converters.dab_sps``; the
numbers below reproduce its 10 kW benchmark (phase shift 22.5 degrees, series current
14.2857 A peak and 13.6775 A rms).
"""

from __future__ import annotations

import math

from common import PRODUCER, q, switch_record, waveform

V1, V2 = 800.0, 400.0  # port voltages, V
N = 2.0  # turns ratio Np/Ns
F_SW = 100e3  # Hz
L_SERIES = 35e-6  # total series inductance referred to the primary, H
POWER = 10e3  # W, port 1 to port 2


def build(power: float = POWER, name: str = "nominal") -> dict:
    """Document for one output power; the default is the 10 kW benchmark point."""
    POWER = power  # noqa: N806 - shadows the module constant for the formulas below
    period = 1.0 / F_SW
    half = period / 2
    v2p = N * V2
    # P = V1 V2' phi (pi - phi) / (2 pi^2 f L), solved for the smaller phi
    phi = (math.pi - math.sqrt(math.pi ** 2 - 8 * math.pi ** 2 * F_SW * L_SERIES * POWER / (V1 * v2p))) / 2
    t_phi = phi / (2 * math.pi) * period
    i0 = -((V1 + v2p) * t_phi + (V1 - v2p) * (half - t_phi)) / (2 * L_SERIES)  # i_L(0)
    i1 = i0 + (V1 + v2p) * t_phi / L_SERIES  # i_L(t_phi)
    # series current i_L, from bridge 1 into the transformer primary
    i_l = [(0, i0, t_phi, i1), (t_phi, i1, half, -i0), (half, -i0, half + t_phi, -i1), (half + t_phi, -i1, period, i0)]

    def scaled(pieces, factor, offset=0.0):
        return [(t0, factor * a + offset, t1, factor * b + offset) for t0, a, t1, b in pieces]

    # bridge currents on the DC side: i_L sign(v_ab) drawn from port 1, n i_L sign(v_cd) fed into port 2
    bridge1 = scaled(i_l[:2], 1) + scaled(i_l[2:], -1)
    bridge2 = scaled(i_l[:1], -N) + scaled(i_l[1:3], N) + scaled(i_l[3:], -N)
    i_dc1 = POWER / V1
    i_dc2 = POWER / V2
    flux_peak = v2p * period / 4  # transformer primary sees the referred secondary bridge voltage
    flux = [(0, -flux_peak + v2p * t_phi, t_phi, -flux_peak), (t_phi, -flux_peak, half + t_phi, flux_peak),
            (half + t_phi, flux_peak, period, -flux_peak + v2p * t_phi)]

    def slot(index, symmetry_class, group, shift, text):
        return {"id": f"switch.s{index}", "description": text, "group": group,
                "symmetry_class": symmetry_class, **({"time_shift": q(shift, "s")} if shift else {})}

    primary, secondary = "class.primary-bridge-switch", "class.secondary-bridge-switch"
    return {
        "kind": "component-stress",
        "schema_version": "0.2.0",
        "id": f"stress.dab-10kw-{name}",
        "description": "Synthetic example: lossless single-phase-shift model of a 10 kW dual active bridge. "
                       "Not a simulation or measurement result.",
        "topology": "dual-active-bridge",
        "operating_point": {
            "id": f"operating-point.{name}",
            "description": f"Requested operating point at {POWER / 1e3:g} kW; not a measurement.",
            "input_voltage": q(V1, "V"), "output_voltage": q(V2, "V"), "output_power": q(POWER, "W"),
            "switching_frequency": q(F_SW, "Hz"), "evidence_refs": []},
        "provenance": {
            "method": "analytical", "fidelity": "ideal_switching", "producer": PRODUCER,
            "model": "Lossless single-phase-shift analysis with an ideal transformer",
            "assumptions": [
                "Ideal switches, no dead time, no output capacitance, no conduction or switching loss.",
                "Stiff DC ports: each port capacitor carries the whole alternating part of its bridge current.",
                "Turns ratio 2, total series inductance 35 uH on the primary side, outside the transformer.",
                "Magnetising current neglected, hence no DC bias and no magnetising ripple in the transformer.",
                f"Phase shift {math.degrees(phi):.4g} degrees solved for the requested power.",
                "Soft commutation is decided from the current direction only; it is a necessary condition, "
                "not a charge-based ZVS verification."]},
        "timeline": {"period": q(period, "s"), "switching_periods": 1},
        "slots": {
            "switches": [
                slot(1, primary, "primary-bridge", 0, "Primary leg A, high side"),
                slot(2, primary, "primary-bridge", half, "Primary leg A, low side"),
                slot(3, primary, "primary-bridge", half, "Primary leg B, high side"),
                slot(4, primary, "primary-bridge", 0, "Primary leg B, low side"),
                slot(5, secondary, "secondary-bridge", 0, "Secondary leg C, high side"),
                slot(6, secondary, "secondary-bridge", half, "Secondary leg C, low side"),
                slot(7, secondary, "secondary-bridge", half, "Secondary leg D, high side"),
                slot(8, secondary, "secondary-bridge", 0, "Secondary leg D, low side")],
            "magnetics": [
                {"id": "magnetic.series-inductor", "description": "Series inductor on the primary side",
                 "symmetry_class": "class.series-inductor", "kind": "inductor",
                 "inductance": q(L_SERIES, "H"),
                 "windings": [{"id": "winding.series-inductor"}]},
                {"id": "magnetic.transformer", "description": "Isolation transformer",
                 "symmetry_class": "class.transformer", "kind": "transformer",
                 "windings": [{"id": "winding.primary", "relative_turns": q(1, "1")},
                              {"id": "winding.secondary", "relative_turns": q(1 / N, "1")}]}],
            "capacitors": [
                {"id": "capacitor.port1", "description": "Port 1 DC-link capacitor",
                 "symmetry_class": "class.port1-capacitor"},
                {"id": "capacitor.port2", "description": "Port 2 DC-link capacitor",
                 "symmetry_class": "class.port2-capacitor"}]},
        "stress": {
            "switches": [
                switch_record(primary, V1, [i_l[:2]], "Reference member S1: gate on from 0 to T/2, carries i_L."),
                switch_record(secondary, V2, [scaled(i_l[1:3], -N)],
                              "Reference member S5: gate on from t_phi to t_phi + T/2, carries -n i_L.")],
            "magnetics": [
                {"symmetry_class": "class.series-inductor",
                 "windings": [{"winding": "winding.series-inductor",
                               "current": waveform(i_l, "A", period)}],
                 "excitation": {"reference_winding": "winding.series-inductor",
                                "flux_linkage": waveform(scaled(i_l, L_SERIES), "V*s", period,
                                                         "Linear inductor: L times the current."),
                                "dc_bias_current": q(0, "A")}},
                {"symmetry_class": "class.transformer",
                 "windings": [
                     {"winding": "winding.primary",
                      "current": waveform(i_l, "A", period, "Into the dotted terminal.")},
                     {"winding": "winding.secondary",
                      "current": waveform(scaled(i_l, N), "A", period, "Out of the dotted terminal.")}],
                 "excitation": {"reference_winding": "winding.primary",
                                "flux_linkage": waveform(flux, "V*s", period),
                                "dc_bias_current": q(0, "A")}}],
            "capacitors": [
                {"symmetry_class": "class.port1-capacitor",
                 "current": waveform(scaled(bridge1, -1, i_dc1), "A", period, "Into the positive terminal."),
                 "voltage": {"dc": q(V1, "V")}},
                {"symmetry_class": "class.port2-capacitor",
                 "current": waveform(scaled(bridge2, 1, -i_dc2), "A", period, "Into the positive terminal."),
                 "voltage": {"dc": q(V2, "V")}}]},
    }
