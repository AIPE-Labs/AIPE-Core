"""Helpers shared by the example generators. Only builds plain Core dictionaries."""

from __future__ import annotations

PRODUCER = {"id": "aipe.core.example-generators", "name": "AIPE Core example generators", "version": "0.2.0"}


def r(x: float) -> float:
    """Round to nine significant digits so that the files are identical on every platform."""
    return float(f"{x:.9g}")


def q(value: float, unit: str) -> dict:
    return {"value": r(value), "unit": unit}


def series(values, unit: str) -> dict:
    return {"unit": unit, "values": [r(v) for v in values]}


def waveform(pieces, unit: str, period: float, description: str | None = None) -> dict:
    """Waveform from linear pieces ``(t0, v0, t1, v1)`` in time order; a jump becomes a step."""
    time, values = [], []
    for t0, v0, t1, v1 in pieces:
        t0, v0, t1, v1 = r(t0), r(v0), r(t1), r(v1)
        if t1 <= t0:
            continue
        if not time or values[-1] != v0:
            time.append(t0)
            values.append(v0)
        time.append(t1)
        values.append(v1)
    time[0], time[-1] = 0.0, r(period)
    values[-1] = values[0] if abs(values[-1] - values[0]) < 1e-6 * max(abs(v) for v in values) else values[-1]
    result = {"time": {"unit": "s", "values": time}, "value": {"unit": unit, "values": values}}
    if description:
        result["description"] = description
    return result


def switch_record(symmetry_class: str, blocking_voltage: float, on_windows, description: str) -> dict:
    """Stress of an ideal switch position from its gate-on windows.

    ``on_windows`` is a list of windows, each a list of linear current pieces
    ``(t0, i0, t1, i1)`` (A, positive forward) covering one gate-on time. Commutation is
    decided from the current direction: turn-on into reverse current is soft; turn-off of
    forward current is hard; turn-off while reverse conducting is lossless for the gate
    event, but the complementary switch then turns on hard and this position sees a
    reverse-recovery event.
    """
    cols = {"t_start": [], "t_end": [], "i_start": [], "i_end": []}
    ev = {"time": [], "kind": [], "voltage": [], "current": [], "commutation": []}

    def event(time, kind, current, commutation):
        for key, value in zip(ev, (time, kind, blocking_voltage, current, commutation)):
            ev[key].append(value)

    for window in on_windows:
        for t0, i0, t1, i1 in window:
            if r(t1) > r(t0):
                for key, value in zip(cols, (t0, t1, i0, i1)):
                    cols[key].append(value)
        t_on, i_on, t_off, i_off = window[0][0], window[0][1], window[-1][2], window[-1][3]
        event(t_on, "turn_on", i_on, "hard" if i_on > 0 else "soft")
        if i_off > 0:
            event(t_off, "turn_off", i_off, "hard")
        else:
            event(t_off, "turn_off", i_off, "soft")
            if i_off < 0:
                event(t_off, "reverse_recovery", i_off, "hard")
    return {
        "symmetry_class": symmetry_class,
        "description": description,
        "blocking_voltage": q(blocking_voltage, "V"),
        "conduction": {"t_start": series(cols["t_start"], "s"), "t_end": series(cols["t_end"], "s"),
                       "i_start": series(cols["i_start"], "A"), "i_end": series(cols["i_end"], "A")},
        "switching": {"time": series(ev["time"], "s"), "kind": ev["kind"],
                      "voltage": series(ev["voltage"], "V"), "current": series(ev["current"], "A"),
                      "commutation": ev["commutation"]},
        "commutation_basis": "current_direction",
    }
