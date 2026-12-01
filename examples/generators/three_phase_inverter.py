"""Component Stress of a 100 kW three-phase two-level inverter example.

A fixture for the contract, not a design. It exercises what the DAB cannot: an AC output
whose fundamental period holds many different switching periods.

Model: ideal switches, stiff 800 V DC link, sine-triangle PWM with natural sampling, one
inductor per phase into a balanced sinusoidal 400 V (line-to-line rms) source without
neutral connection. The pulse number is 201, an odd multiple of three, so the three
phases are identical apart from a third of the fundamental period and a low-side switch
sees what its high-side switch saw half a period earlier.
"""

from __future__ import annotations

import math

from common import PRODUCER, q, switch_record, waveform

V_DC = 800.0  # V
V_LL = 400.0  # V rms line-to-line at the AC source
F_OUT = 50.0  # Hz
PULSES = 201  # switching periods per fundamental period
F_SW = PULSES * F_OUT  # 10.05 kHz
POWER = 100e3  # W delivered to the AC source
POWER_FACTOR = 0.9  # lagging
L_PHASE = 250e-6  # H per phase

OMEGA = 2 * math.pi * F_OUT
PERIOD = 1 / F_OUT
T_SW = PERIOD / PULSES
E_PEAK = V_LL * math.sqrt(2.0 / 3.0)  # phase voltage amplitude of the AC source
I_PEAK = POWER / (math.sqrt(3) * V_LL * POWER_FACTOR) * math.sqrt(2)
PHI = math.acos(POWER_FACTOR)
# inverter phase voltage phasor V = E + j w L I, with E on the real axis and I lagging by PHI
_V = complex(E_PEAK, 0) + 1j * OMEGA * L_PHASE * I_PEAK * complex(math.cos(-PHI), math.sin(-PHI))
MODULATION = abs(_V) / (V_DC / 2)
THETA_V = math.atan2(_V.imag, _V.real)
PHASES = (0.0, 2 * math.pi / 3, 4 * math.pi / 3)  # lag of phases a, b, c


def reference(t: float, lag: float) -> float:
    return MODULATION * math.cos(OMEGA * t + THETA_V - lag)


def source_integral(t: float, lag: float) -> float:
    """Integral of the source phase voltage from 0 to t."""
    return E_PEAK * (math.sin(OMEGA * t - lag) - math.sin(-lag)) / OMEGA


def gate_windows(lag: float) -> list[tuple[float, float]]:
    """High-side on windows of one phase: reference above a triangle that starts each period at +1."""
    windows = []
    for k in range(PULSES):
        on, off = 0.25, 0.75
        for _ in range(8):  # fixed-point solution of reference(t) = carrier(t)
            on = (1 - reference((k + on) * T_SW, lag)) / 4
            off = (3 + reference((k + off) * T_SW, lag)) / 4
        windows.append(((k + on) * T_SW, (k + off) * T_SW))
    return windows


def solve():
    """Breakpoints, switch states between them and the three phase currents at the breakpoints."""
    windows = [gate_windows(lag) for lag in PHASES]
    instants = sorted({0.0, PERIOD, *(t for phase in windows for window in phase for t in window)})
    states = []
    for t0, t1 in zip(instants, instants[1:]):
        middle = 0.5 * (t0 + t1)
        states.append(tuple(int(any(a < middle < b for a, b in phase)) for phase in windows))
    currents = []
    for x, lag in enumerate(PHASES):
        volt_seconds, values = 0.0, [0.0]
        for (t0, t1), state in zip(zip(instants, instants[1:]), states):
            volt_seconds += V_DC * (3 * state[x] - sum(state)) / 3 * (t1 - t0)
            values.append((volt_seconds - source_integral(t1, lag)) / L_PHASE)
        mean = sum(0.5 * (values[k] + values[k + 1]) * (instants[k + 1] - instants[k])
                   for k in range(len(states))) / PERIOD
        last = values[-1]  # residual volt-seconds of the sampled modulation, spread evenly
        currents.append([v - mean - last * (t / PERIOD - 0.5) for v, t in zip(values, instants)])
    return windows, instants, states, currents


def high_side_windows(phase: int, solution=None):
    """Current pieces of the high-side switch of one phase during each gate-on window."""
    windows, instants, _, currents = solution or solve()
    index = {t: k for k, t in enumerate(instants)}
    result = []
    for t_on, t_off in windows[phase]:
        a, b = index[t_on], index[t_off]
        result.append([(instants[k], currents[phase][k], instants[k + 1], currents[phase][k + 1])
                       for k in range(a, b)])
    return result


def build() -> dict:
    solution = solve()
    _, instants, states, currents = solution
    spans = list(zip(instants, instants[1:]))
    phase_a = [(t0, currents[0][k], t1, currents[0][k + 1]) for k, (t0, t1) in enumerate(spans)]
    # current drawn from the DC link: sum of the phase currents whose high-side switch is on
    link = [(t0, sum(s * i[k] for s, i in zip(state, currents)), t1, sum(s * i[k + 1] for s, i in zip(state, currents)))
            for k, ((t0, t1), state) in enumerate(zip(spans, states))]
    link_mean = sum(0.5 * (a + b) * (t1 - t0) for t0, a, t1, b in link) / PERIOD
    capacitor = [(t0, link_mean - a, t1, link_mean - b) for t0, a, t1, b in link]
    switch_class, inductor_class = "class.bridge-switch", "class.phase-inductor"
    third = PERIOD / 3

    def switch(name, side, shift):
        return {"id": f"switch.{name}-{side}", "description": f"Phase {name.upper()}, {side} side",
                "group": "bridge", "symmetry_class": switch_class,
                **({"time_shift": q(shift, "s")} if shift else {})}

    return {
        "kind": "component-stress",
        "schema_version": "0.2.0",
        "id": "stress.inverter-100kw-nominal",
        "description": "Synthetic example: ideal-switch model of a 100 kW three-phase two-level inverter. "
                       "Not a design, a simulation or a measurement result. The switching frequency is "
                       "10.05 kHz on purpose: 201 pulses per 50 Hz period, an odd multiple of three, make "
                       "the six switch positions exactly one symmetry class. With 10 kHz (200 pulses) the "
                       "time shifts of a third and a half period would not be whole carrier periods.",
        "topology": "three-phase-two-level-inverter",
        "operating_point": {
            "id": "operating-point.nominal",
            "description": "100 kW into a 400 V, 50 Hz three-phase source at power factor 0.9 lagging; "
                           "not a measurement.",
            "input_voltage": q(V_DC, "V"), "output_voltage": q(V_LL, "V"), "output_power": q(POWER, "W"),
            "switching_frequency": q(F_SW, "Hz"), "output_frequency": q(F_OUT, "Hz"),
            "output_phase_count": 3, "displacement_angle": q(PHI, "rad"), "evidence_refs": []},
        "provenance": {
            "method": "analytical", "fidelity": "ideal_switching", "producer": PRODUCER,
            "model": "Switched three-phase model with ideal switches and exact volt-second integration",
            "assumptions": [
                "Ideal switches, no dead time, no output capacitance, no conduction or switching loss.",
                "Stiff DC link: the capacitor carries the whole alternating part of the bridge input current.",
                f"Sine-triangle PWM, natural sampling, {PULSES} pulses per fundamental period, "
                f"modulation index {MODULATION:.4f} (phase amplitude over half the DC-link voltage).",
                "250 uH linear inductor per phase into a balanced sinusoidal source, no neutral connection.",
                "Currents are exact at the switching instants and taken as linear between them; the source "
                "voltage curvature inside one interval is neglected (below 0.1 percent of the peak current).",
                "Soft commutation is decided from the current direction only."]},
        "timeline": {"period": q(PERIOD, "s"), "switching_periods": PULSES},
        "slots": {
            "switches": [switch("a", "high", 0), switch("b", "high", third), switch("c", "high", 2 * third),
                         switch("a", "low", PERIOD / 2), switch("b", "low", PERIOD / 2 + third),
                         switch("c", "low", PERIOD / 6)],
            "magnetics": [
                {"id": f"magnetic.phase-inductor-{name}", "description": f"Phase {name.upper()} filter inductor",
                 "symmetry_class": inductor_class, **({"time_shift": q(k * third, "s")} if k else {}),
                 "kind": "inductor",
                 "inductance": q(L_PHASE, "H"),
                 "windings": [{"id": "winding.phase-inductor"}]} for k, name in enumerate("abc")],
            "capacitors": [{"id": "capacitor.dc-link", "description": "DC-link capacitor bank",
                            "symmetry_class": "class.dc-link-capacitor"}]},
        "stress": {
            "switches": [switch_record(switch_class, V_DC, high_side_windows(0, solution),
                                       "Reference member: phase A high side, carries the phase current "
                                       "(positive out of the bridge) while its gate is on.")],
            "magnetics": [
                {"symmetry_class": inductor_class,
                 "windings": [{"winding": "winding.phase-inductor",
                               "current": waveform(phase_a, "A", PERIOD, "Out of the bridge.")}],
                 "excitation": {"reference_winding": "winding.phase-inductor",
                                "flux_linkage": waveform([(t0, L_PHASE * a, t1, L_PHASE * b) for t0, a, t1, b in phase_a],
                                                         "V*s", PERIOD, "Linear inductor: L times the current."),
                                "dc_bias_current": q(0, "A")}}],
            "capacitors": [
                {"symmetry_class": "class.dc-link-capacitor",
                 "current": waveform(capacitor, "A", PERIOD, "Into the positive terminal."),
                 "voltage": {"dc": q(V_DC, "V")}}]},
    }
