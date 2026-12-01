"""Piecewise-linear periodic waveforms, the only waveform form in Core documents."""

from __future__ import annotations

import cmath
import math
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

# Three-point Gauss-Legendre nodes and weights on [0, 1]; exact for polynomials up to degree 5.
_GAUSS = (
    (0.5 - math.sqrt(0.15), 5.0 / 18.0),
    (0.5, 8.0 / 18.0),
    (0.5 + math.sqrt(0.15), 5.0 / 18.0),
)


def linear_average(function: Callable[[float], float], start: float, end: float) -> float:
    """Mean of ``function(x)`` while x moves linearly from ``start`` to ``end``."""
    return sum(weight * function(start + node * (end - start)) for node, weight in _GAUSS)


@dataclass(frozen=True)
class Waveform:
    """One period of a piecewise-linear quantity.

    ``time`` is in seconds, non-decreasing, from 0 to the period. Two equal instants
    make a step. ``values`` are in ``unit``.
    """

    time: tuple[float, ...]
    values: tuple[float, ...]
    unit: str
    description: str | None = field(default=None, compare=False)

    def __post_init__(self) -> None:
        if len(self.time) != len(self.values) or len(self.time) < 2:
            raise ValueError("A waveform needs at least two points and one value per instant")
        if self.time[0] != 0.0 or self.time[-1] <= 0.0:
            raise ValueError("Waveform time must start at 0 and end at a positive period")
        if any(b < a for a, b in zip(self.time, self.time[1:])):
            raise ValueError("Waveform time must be non-decreasing")

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Waveform":
        return cls(
            tuple(float(t) for t in data["time"]["values"]),
            tuple(float(v) for v in data["value"]["values"]),
            data["value"]["unit"],
            data.get("description"),
        )

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "time": {"unit": "s", "values": list(self.time)},
            "value": {"unit": self.unit, "values": list(self.values)},
        }
        if self.description:
            result["description"] = self.description
        return result

    @property
    def period(self) -> float:
        return self.time[-1]

    def _segments(self):
        for k in range(len(self.time) - 1):
            duration = self.time[k + 1] - self.time[k]
            if duration > 0.0:
                yield self.time[k], duration, self.values[k], self.values[k + 1]

    def mean(self) -> float:
        return sum(d * 0.5 * (a + b) for _, d, a, b in self._segments()) / self.period

    def rms(self) -> float:
        return math.sqrt(sum(d * (a * a + a * b + b * b) / 3.0 for _, d, a, b in self._segments()) / self.period)

    def maximum(self) -> float:
        return max(self.values)

    def minimum(self) -> float:
        return min(self.values)

    def peak(self) -> float:
        """Largest absolute value."""
        return max(abs(v) for v in self.values)

    def peak_to_peak(self) -> float:
        return self.maximum() - self.minimum()

    def at(self, t: float) -> float:
        """Value at time ``t`` (taken modulo the period; at a step, the value after it)."""
        t = t % self.period
        value = self.values[0]
        for start, duration, a, b in self._segments():
            if t < start:
                break
            value = b if t >= start + duration else a + (b - a) * (t - start) / duration
        return value

    def average_of(self, function: Callable[[float], float]) -> float:
        """Time average of ``function(value)``; exact when it is a polynomial up to degree 5."""
        return sum(d * linear_average(function, a, b) for _, d, a, b in self._segments()) / self.period

    def integral_peak_to_peak(self) -> float:
        """Peak-to-peak of the running integral of the alternating part.

        For a capacitor current in A this is the charge ripple in C; divided by the
        capacitance it is the voltage ripple.
        """
        mean = self.mean()
        running, low, high = 0.0, 0.0, 0.0
        for _, d, a, b in self._segments():
            a, b = a - mean, b - mean
            if a * b < 0.0:  # the integral has an extremum inside the segment
                d0 = d * a / (a - b)
                inside = running + 0.5 * a * d0
                low, high = min(low, inside), max(high, inside)
            running += 0.5 * (a + b) * d
            low, high = min(low, running), max(high, running)
        return high - low

    def harmonics(self, orders: range | list[int]) -> list[tuple[float, float, float]]:
        """``(frequency in Hz, rms amplitude, phase in rad)`` of each harmonic order of 1/period.

        Exact Fourier coefficients of the piecewise-linear waveform; order 0 gives the mean
        with phase 0. The phase refers to ``amplitude * cos(2 pi f t + phase)``.
        """
        period = self.period
        result = []
        for n in orders:
            if n == 0:
                result.append((0.0, abs(self.mean()), 0.0))
                continue
            w = 2.0 * math.pi * n / period
            total = 0j
            for start, d, a, b in self._segments():
                slope = (b - a) / d
                e0, e1 = cmath.exp(-1j * w * start), cmath.exp(-1j * w * (start + d))
                # integral of (a + slope (t - start)) exp(-j w t) dt over the segment
                total += (b * e1 - a * e0) / (-1j * w) - slope * (e1 - e0) / (-1j * w) ** 2
            coefficient = 2.0 * total / period
            result.append((n / period, abs(coefficient) / math.sqrt(2.0), cmath.phase(coefficient)))
        return result

    def shifted(self, delay: float) -> "Waveform":
        """The same waveform delayed by ``delay`` seconds, wrapped into one period."""
        period = self.period
        delay = delay % period
        if delay == 0.0:
            return self
        cut = period - delay  # this instant of the original becomes t = 0
        head, tail = [], []
        for k in range(len(self.time) - 1):
            t0, t1, a, b = self.time[k], self.time[k + 1], self.values[k], self.values[k + 1]
            if t1 <= cut:
                tail.append((t0 + delay, a, t1 + delay, b))
            elif t0 >= cut:
                head.append((t0 - cut, a, t1 - cut, b))
            else:
                middle = a + (b - a) * (cut - t0) / (t1 - t0)
                tail.append((t0 + delay, a, period, middle))
                head.append((0.0, middle, t1 - cut, b))
        time, values = [], []
        for t0, a, t1, b in head + tail:
            if not time or time[-1] != t0 or values[-1] != a:
                time.append(t0)
                values.append(a)
            time.append(t1)
            values.append(b)
        # Rounding in t + delay must not push an instant outside the period or out of order.
        for k in range(len(time)):
            time[k] = min(period, max(time[k], time[k - 1] if k else 0.0))
        time[0], time[-1] = 0.0, period
        return Waveform(tuple(time), tuple(values), self.unit, self.description)
