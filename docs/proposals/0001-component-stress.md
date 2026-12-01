# Proposal 0001: `aipe_core` package and the Component Stress contract (Core 0.2.0)

Status: accepted for 0.2.0. The normative text is [../component-stress.md](../component-stress.md);
this page records the decision and the alternatives.

## Problem

Core 0.1 could not be imported, so two repositories copied it, and nothing in Core
described what a circuit model hands to a component model. Every downstream model
(device loss, magnetics, thermal) therefore reads DAB-specific data.

## Objects

One new document, **Component Stress** (`schemas/component-stress.schema.json`), produced
by a circuit-level model for one operating point:

| Part | Content | Where the shape comes from |
| --- | --- | --- |
| `operating_point` | Core operating point, plus optional AC fields (`output_frequency`, `output_phase_count`, `displacement_angle`) | Core 0.1 `operating-point.schema.json` |
| `provenance` | `method` (`analytical`, `simulated`, `measured`), `fidelity` (`averaged`, `ideal_switching`, `detailed_switching`, `as_measured`), `producer {id, version}`, `model`, `assumptions`, `artifacts` | Core evidence kinds and attribution; `source` field of Semiconductor-Database `SwitchStress`; `model`/`assumptions` of Electrical-Design `analyse()` |
| `timeline` | `period` over which every waveform and event list is defined, `switching_periods` in it, `periodic` flag | `window{t0,t1,cycles}` of the simulation waveform summary |
| `slots` | `switches`, `magnetics` (with `windings`), `capacitors`; each slot has `id`, `symmetry_class`, `time_shift` | `leg`/`side`/`bridge` of the simulation summary, generalised; Magnetics-Design channel roles for windings |
| `stress.switches[]` | per symmetry class: `blocking_voltage`; `conduction` intervals `(t_start, t_end, i_start, i_end, gate)`; `switching` events `(time, kind, voltage, current, commutation)`; `commutation_basis` | `SwitchStress` (`turn_on_currents`, `turn_off_currents`, `blocking_voltages`, `zvs_turn_on`) and its sign convention (positive = forward, drain to source); `ZVS_EVIDENCE_LABEL` of Electrical-Design |
| `stress.magnetics[]` | per winding a current waveform; `excitation` with `flux_linkage` waveform (V*s, zero mean) on a reference winding and `dc_bias_current` | `TransformerExcitation` and `PiecewiseLinear` of Magnetics-Design; `waveform_breakpoints` of Electrical-Design |
| `stress.capacitors[]` | current waveform and/or rms spectrum; `voltage {dc, ripple_peak_to_peak?}` | port metrics of the simulation summary (which has no capacitor current today) |

A waveform is always piecewise linear: `{"time": {"unit": "s", "values": [...]},
"value": {"unit": "A", "values": [...]}}`, from `0` to `timeline.period`; a repeated
instant is a step. This is the JSON waveform layout Magnetics-Design already reads, and
is exact for ideal-switch models. Symmetric positions share one stress record: a member
of a symmetry class sees the class record delayed by its `time_shift`.

Around this document: a **Component Stress Set** orders several documents of one design
(rated, worst case, partial load, corners, mission-profile bins) with a role and an
optional weight per member. The stress is that of a switch *position*, whatever realises
it. `slots` and `stress` accept further kinds that a consumer ignores when it does not
know them, so that conductors, filters or sensors can be added without a breaking change.

The Python package `aipe_core` ships the schemas (0.1.0 frozen and 0.2.0), `load`,
`dump`, `validate`, `migrate_state`, and typed objects (`ComponentStress`, `Waveform`,
`SwitchStress`, `MagneticStress`, `CapacitorStress`) with the reductions consumers need
(rms, mean, peak, harmonics, integrals of a loss function over conduction, event lists).
It has no required dependency; validation needs the optional `jsonschema` extra.

## The two time scales

In a DAB the switching period is the repetition period. In an inverter the duty cycle,
the switched current and the ripple change over the 50 Hz period: 200 different
switching periods at 10 kHz.

**Decision: `timeline.period` is the full repetition period (the fundamental period for
an inverter, the switching period for a DAB) and every interval, event and waveform is
listed in time order over it.** There is no separate "per switching period" object; a DAB
document is simply the case with one switching period in the timeline.

Alternatives considered:

| Representation | What the consumer loses | Verdict |
| --- | --- | --- |
| One steady switching period plus scalars (0.1 practice) | Everything that varies over the fundamental; not usable for an inverter | Rejected: only works for the DAB |
| Scalars per component (rms, average, mean switched current) | Temperature-dependent conduction loss needs the current distribution, not only rms; switching energy is not linear in current; no flux trajectory for core loss | Rejected as the interchange; available as derived values |
| Distribution of events (histogram of switched current and voltage, duty-weighted current density) | Exact mean losses, but time order is gone: no junction-temperature ripple at the fundamental, no correlation of loss with instantaneous temperature, no minor-loop position on the B-H curve for magnetics, no capacitor spectrum | Rejected as the interchange; `SwitchStress.event_histogram()` derives it |
| Uniformly sampled waveforms over the fundamental period | Switching instants and switched currents must be re-detected from samples (the threshold logic in `stress_from_waveform`), with an error set by the sampling step; large files | Rejected as the interchange; allowed as an attached artifact |
| **Time-ordered intervals, events and piecewise-linear waveforms over the full period** | Nothing within the producer's model. The producer's fidelity (for example no dead time) is stated in `provenance` | **Chosen** |

Cost of the choice: document size grows with the frequency ratio (about 200 kB at
10 kHz / 50 Hz for the worked example). A weight for repeated identical periods can be
added later without breaking documents; it is not in 0.2.0 because it distorts the
fundamental-frequency trajectory and no consumer needs it yet.

## What stays compatible

- The 0.1.0 schemas stay at their tagged URLs and are shipped unchanged inside the
  package; a 0.1.0 Engineering State validates as 0.1.0 without modification.
- Engineering State 0.2.0 is a superset of 0.1.0 (more units, optional AC operating-point
  fields, optional `component_stress` references). `migrate_state` upgrades a 0.1.0 state.
- `scripts/validate.py`, `validate_state(state, schema_dir)`, `requirements-dev.txt`,
  `schemas/engineering-state.schema.json` and the DAB example keep their paths, because
  AIPE-Workflows, AIPE-Semiconductor-Database and AIPE-Magnetics-Design load them by path.

## Not in 0.2.0

From the Semiconductor-Database conventions comparison, 0.2.0 takes proposal 1 (one unit
list) and proposal 6 (artifact `size_bytes`, `role`). Proposals 2 to 5 and 7 (quantity
uncertainty, per-value data class, statistic, rights, contribution status) change the
databases, not the circuit-to-component hand-over, and are left for a later release.
