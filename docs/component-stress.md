# Component Stress contract (Core 0.2.0)

A **Component Stress** document is what a circuit-level model hands to component-level
models for one operating point. It is written so that a device-loss model, a magnetics
model, a capacitor model and a thermal model can each do their work from it alone,
without knowing which topology produced it.

- Schemas: [`component-stress.schema.json`](../schemas/component-stress.schema.json) and
  [`component-stress-set.schema.json`](../schemas/component-stress-set.schema.json)
- Python: `aipe_core.load_component_stress(path)` returns a typed `ComponentStress`,
  `aipe_core.load_stress_set(path)` a `StressSet`
- Worked examples: [10 kW dual active bridge](../examples/dab-10kw/component-stress.json),
  [100 kW three-phase two-level inverter](../examples/inverter-100kw/component-stress.json),
  [a set of two DAB operating points](../examples/dab-10kw/component-stress-set.json)
- Models that consume it: [`examples/consumers.py`](../examples/consumers.py)
- Design record: [proposals/0001-component-stress.md](proposals/0001-component-stress.md)

## Document

| Field | Meaning |
| --- | --- |
| `kind` | Always `"component-stress"` |
| `schema_version` | `"0.2.0"` |
| `id`, `description` | Identifier (Core id pattern) and free text |
| `topology` | Label of the producing topology. Informative: a consumer must not branch on it |
| `operating_point` | Core operating point (see below) |
| `provenance` | How the stress was obtained; applies to every record that has none of its own |
| `timeline` | The period over which everything is defined |
| `slots` | The component positions the topology declares |
| `stress` | One record per symmetry class of slots |
| `extensions` | Namespaced additions, as elsewhere in Core |

All physical values are SI. A scalar is `{"value": 800, "unit": "V"}`. A column is
`{"unit": "A", "values": [...]}`. The schema fixes the unit of every field.

### Operating point

The 0.1 operating point (`input_voltage`, `output_voltage`, `output_power`,
`switching_frequency`, `ambient_temperature`) plus three optional fields for an AC
output: `output_frequency`, `output_phase_count` and `displacement_angle` (rad, positive
when the current lags). With `output_frequency`, `output_voltage` is the rms
line-to-line voltage (rms phase voltage for a single phase) and `output_power` the
active power. `evidence_refs` is required by the schema and may be empty here; evidence
is tracked in the Engineering State that refers to the document.

### Provenance

| Field | Values |
| --- | --- |
| `method` | `analytical`, `simulated`, `measured` |
| `fidelity` | `averaged` (no switching ripple), `ideal_switching` (ideal switches, no dead time or parasitics), `detailed_switching` (device and parasitic behaviour modelled), `as_measured` |
| `producer` | `{id, version, name?}` of the tool that wrote the document |
| `model`, `assumptions` | Free text; list every simplification a consumer should know |
| `artifacts` | Files the stress was reduced from, for example a waveform dataset with its SHA-256 |

A stress record may carry its own `provenance`, for example simulated switch stress next
to analytical capacitor stress.

### Timeline: one period that holds both time scales

```json
"timeline": {"period": {"value": 0.02, "unit": "s"}, "switching_periods": 201}
```

`period` is the repetition period of the whole document: the switching period of a
DC-DC converter, the fundamental period of an inverter. Every interval, event and
waveform is given in time order from `0` to `period`. A DC-DC document is the case
`switching_periods: 1`; nothing else differs. `periodic: false` marks a representative
window that does not close on itself (for example a measurement); then mean values
describe the window only.

Nothing is averaged or binned in the document. Reductions are computed by the consumer
(the package provides them) and each loses something:

| View | Obtained with | What it loses |
| --- | --- | --- |
| Full sequence (the document) | | Nothing within the producer's model |
| Loss over time | `SwitchStress.loss_profile(windows, ...)` | Detail below the window width |
| Mean loss | `conduction_loss`, `switching_loss` | Junction-temperature ripple at the fundamental; the loss is evaluated at one temperature |
| Scalars | `current_rms()`, `current_avg()`, peaks | The current distribution: only a purely resistive conduction loss is exact |
| Event histogram | `event_histogram()` | Time order, and the current within a bin |
| Harmonics | `Waveform.harmonics(orders)` | Exact per harmonic; the phase relation is lost if only rms values are kept |

### Slots and symmetry classes

```json
"slots": {
  "switches":   [{"id": "switch.a-high", "symmetry_class": "class.bridge-switch", "time_shift": {"value": 0, "unit": "s"}, "group": "bridge"}],
  "magnetics":  [{"id": "magnetic.transformer", "symmetry_class": "class.transformer", "kind": "transformer",
                  "windings": [{"id": "winding.primary", "relative_turns": {"value": 1, "unit": "1"}},
                               {"id": "winding.secondary", "relative_turns": {"value": 0.5, "unit": "1"}}]}],
  "capacitors": [{"id": "capacitor.dc-link", "symmetry_class": "class.dc-link-capacitor"}]
}
```

A slot is one physical position. Slots that see the same stress apart from a delay share
a `symmetry_class`, and the stress is written once for the class. A slot with
`time_shift` *d* sees the class record delayed by *d* (modulo the period); the record
describes the member with shift 0. The DAB example has eight switches in two classes; the
inverter example has six switches in one class.

- `group` is a free label for positions that belong together mechanically (a bridge, a
  module, a heat sink). It is a hint for thermal and layout tools.
- Magnetic slots have a `kind` (`inductor`, `transformer`, `coupled_inductor`, `other`,
  as in the Core magnetics schema) and `windings`. `relative_turns` is the turns of a
  winding divided by the turns of the reference winding, when the circuit model fixes it.
  `inductance` and `leakage_inductance` are the values the circuit model assumed.
- Capacitor slots may carry the `capacitance` the circuit model assumed.

`switches`, `magnetics` and `capacitors` are required and may be empty.

**Other kinds.** `slots` and `stress` may hold further lists under other lower-case
names, for example `conductors`, `filters` or `sensors`. Such a slot needs only `id` and
`symmetry_class`, such a stress record only `symmetry_class`; everything else in them is
open. The checker applies the generic rules (unique ids, one record per class) and
nothing more. **A consumer ignores kinds it does not know.** This is how a later release
adds a kind without breaking a 0.2.0 reader; `ComponentStress.other_kinds` exposes them
as plain dictionaries.

### Switch stress

```json
{"symmetry_class": "class.primary-bridge-switch",
 "blocking_voltage": {"value": 800, "unit": "V"},
 "conduction": {"t_start": {"unit": "s", "values": [0, 6.25e-07]},
                "t_end":   {"unit": "s", "values": [6.25e-07, 5e-06]},
                "i_start": {"unit": "A", "values": [-14.2857143, 14.2857143]},
                "i_end":   {"unit": "A", "values": [14.2857143, 14.2857143]}},
 "switching":  {"time": {"unit": "s", "values": [0, 5e-06]},
                "kind": ["turn_on", "turn_off"],
                "voltage": {"unit": "V", "values": [800, 800]},
                "current": {"unit": "A", "values": [-14.2857143, 14.2857143]},
                "commutation": ["soft", "hard"]},
 "commutation_basis": "current_direction"}
```

**The stress belongs to the position, not to the device.** Currents are the total
current of the switch position, however the position is realised: one discrete, several
in parallel, a power module, or a switch with a separate anti-parallel diode. The
producer does not change when the realisation does. A consumer that parallels *n*
devices divides the current itself; the same inverter stress serves a discrete device at
10 kW and a module at 100 kW.

**Conduction** is a table of intervals, one column per field. In an interval the current
is linear from `i_start` to `i_end`. Outside the intervals the current is zero.

- Sign: positive current is forward (drain to source, collector to emitter); negative
  current is reverse conduction (third quadrant, body diode or anti-parallel diode). The
  document does not say which element carries reverse current: that depends on the
  device, which the consumer chooses.
- `gate` (optional column, `on` or `off`, default `on`) tells whether the gate is on
  during the interval. Together with the sign this is all a consumer needs to assign the
  current to an element of its chosen realisation: forward current to the switch;
  reverse current with the gate on to the channel (unipolar device) or the diode
  (bipolar device with anti-parallel diode); reverse current with the gate off, as in a
  dead time, to the diode.
- Intervals are in time order and do not overlap. A linear current through zero may be
  one interval.

**Switching** is a table of events in time order.

| `kind` | `voltage` | `current` |
| --- | --- | --- |
| `turn_on` | Off-state voltage before the event | Current of the position just after it |
| `turn_off` | Off-state voltage after the event | Current just before it |
| `reverse_recovery` | Voltage the position blocks afterwards | Reverse current (negative) that the complementary switch commutates away |

`commutation` is `hard`, `soft` or `unknown`. A soft event dissipates no switching
energy in this position. `commutation_basis` says how soft was decided:
`current_direction` (necessary condition only), `charge_based` (output-capacitance
charge balance) or `voltage_waveform` (read from the drain-source voltage). A consumer
that needs a ZVS guarantee must not accept `current_direction`.

How often an event happens is not a field: every event is listed once per occurrence in
the period, so the rate of a kind of event is its count divided by `timeline.period`.

`blocking_voltage` is the highest off-state voltage of the position, for the voltage
rating. Overshoot belongs here only when the producer models it.

### Magnetic stress

```json
{"symmetry_class": "class.transformer",
 "windings": [{"winding": "winding.primary",   "current": {"time": {...}, "value": {"unit": "A", "values": [...]}}},
              {"winding": "winding.secondary", "current": {...}}],
 "excitation": {"reference_winding": "winding.primary",
                "flux_linkage": {"time": {...}, "value": {"unit": "V*s", "values": [...]}},
                "dc_bias_current": {"value": 0, "unit": "A"}}}
```

- One current waveform per declared winding, with its DC component included.
- `flux_linkage` is the integral of the reference-winding voltage with its mean removed,
  in V*s. Flux density follows as B(t) = flux_linkage(t) / (N A_e); the peak-to-peak
  value gives the volt-seconds.
- `dc_bias_current` is the mean magnetising current referred to the reference winding.
  For an inductor it equals the mean winding current. It is separate because a voltage
  integral cannot carry a DC flux.
- A winding entry may carry its own optional `flux_linkage` (same form, zero mean) where
  its volt-seconds differ from the reference winding scaled by the turns: with
  significant leakage, or in components with more than one flux path. 0.2.0 defines no
  further rules for coupled or multi-phase magnetics; the field keeps the door open.
- For a component whose flux follows a low-frequency current (an inverter filter
  inductor), the waveform over the fundamental period carries the major loop and every
  minor loop at its position on it.

### Capacitor stress

```json
{"symmetry_class": "class.dc-link-capacitor",
 "current": {"time": {...}, "value": {"unit": "A", "values": [...]}},
 "voltage": {"dc": {"value": 800, "unit": "V"}}}
```

- `current` is positive into the positive terminal and has zero mean in a periodic
  timeline.
- A source that has no waveform gives `current_spectrum` instead:
  `{"frequency": {"unit": "Hz", "values": [...]}, "rms": {"unit": "A", "values": [...]}}`.
  At least one of the two is required.
- `voltage.dc` is the mean voltage. `voltage.ripple_peak_to_peak` is given only when the
  producer assumed a capacitance; otherwise the consumer computes it from the charge
  ripple, `CapacitorStress.charge_ripple() / C`.

### Waveforms

Every waveform is piecewise linear:

```json
{"time": {"unit": "s", "values": [0, 6.25e-07, 5e-06, 5.625e-06, 1e-05]},
 "value": {"unit": "A", "values": [-14.2857143, 14.2857143, 14.2857143, -14.2857143, -14.2857143]}}
```

Time starts at 0, ends at `timeline.period` and never decreases. Two equal instants make
a step. This form is exact for ideal-switch models and is what the simulation and
magnetics code already use internally. Sampled data fits it directly (each sample is a
breakpoint); a large dataset may also be attached as a `provenance.artifacts` entry.

## Sets of operating points

A design is judged over several operating points: sized on the worst one, scored on a
weighted mean. A **Component Stress Set** is the ordered collection:

```json
{"kind": "component-stress-set", "schema_version": "0.2.0", "id": "stress-set.dab-10kw",
 "weight_basis": "time",
 "members": [
   {"id": "member.rated",     "role": "rated",        "weight": 0.3,
    "document": {"uri": "component-stress.json", "media_type": "application/json"}},
   {"id": "member.half-load", "role": "partial_load", "weight": 0.7,
    "document": {"uri": "component-stress-half-load.json", "media_type": "application/json"}}]}
```

| Field | Meaning |
| --- | --- |
| `members` | In the producer's order. Each has an `id`, a `role` and either `document` (an artifact; a relative `uri` is relative to the set file) or `stress` (the document embedded) |
| `role` | `rated`, `worst_case`, `partial_load`, `corner` (voltage corner), `mission_profile` (one bin of a profile), `other` |
| `weight` | Relative share, 0 or more; normalised by the consumer. A member without weight is used for sizing only and takes no part in weighted means |
| `weight_basis` | `time` or `energy`: what the weights are shares of. Required when a weight is given |

Each member is a complete Component Stress document with its own operating point. All
members of a set describe the same design, so they declare the same slots; the checker
does not enforce this in 0.2.0.

```python
stress_set = aipe_core.load_stress_set("component-stress-set.json")
mean_loss = stress_set.weighted_mean(lambda stress: total_loss(stress))        # scoring
member, hottest = stress_set.worst(lambda stress: junction_temperature(stress))  # sizing
```

An Engineering State refers to a set, or to a single document, under `component_stress`.

## Cost in an optimisation loop

Nothing requires a file. A producer builds `ComponentStress`, `SwitchStress`, `Waveform`
and `StressSet` objects directly and hands them to the consumers in memory; `to_dict`
is needed only at an interface. Neither construction nor `from_dict` validates. Validation (`aipe_core.validate`) is a
separate step, needed once per producer at an interface, not once per candidate.

Measured with CPython 3.13 on one core, for the inverter example and for the same model
at ten times the pulse number:

| | 10.05 kHz / 50 Hz (201 pulses) | 100.05 kHz / 50 Hz (2001 pulses) |
| --- | --- | --- |
| JSON size | 0.2 MB | 1.9 MB |
| `dumps` / `loads` | 4 ms / 1 ms | 70 ms / about 15 ms |
| `validate` | 65 ms | 730 ms |
| `ComponentStress.from_dict` | 2 ms | 12 ms |
| Device loss of one switch class (conduction and switching) | 1 ms | 6 ms |
| `event_histogram()` | 0.1 ms | 1.3 ms |
| `loss_profile(48, ...)` | 4 ms | 32 ms |
| Capacitor rms / spectrum up to order 1200 | 0.4 ms / 1 s | about 4 ms / about 10 s |

So the 100 kHz inverter is practical as typed objects in memory (tens of milliseconds
per candidate and operating point) and acceptable as a 2 MB file at an interface. What
is not practical inside a loop is validating every candidate or computing a full
spectrum; do the first once, and ask for the few harmonic orders that matter.

Values marked "about" are scaled from the first column, not measured.

Above that (several hundred kilohertz on a 50 Hz fundamental) the full sequence becomes
tens of megabytes as a file. 0.2.0 defines no reduced form for this case, on purpose: a
thinned sequence would silently change rms values and event rates. Until a release adds
a weight for repeated periods, a producer in that range should keep the typed objects in
memory, write the file only at an interface that needs it, and attach the underlying
waveform as an artifact. A consumer that only needs mean losses can reduce the sequence
once with `event_histogram()` and the scalar methods and keep those.

## What the checker verifies

`aipe_core.validate(document)` returns a list of diagnostics, empty when the document
conforms. Beyond the schema it checks that columns of a table have equal length, that
intervals are ordered and inside the period, that events are in time order and do not
exceed `blocking_voltage`, that waveforms span the timeline, that flux linkage has zero
mean, that every symmetry class used by a slot has exactly one stress record (and the
reverse), that winding currents match the declared windings, that slot ids are unique,
and that `timeline` agrees with `switching_frequency` and `output_frequency`. For a set
it checks member ids, weights and every embedded document.

Validation needs the optional `jsonschema` dependency
(`pip install "aipe-core[validation]"`). Loading documents and using the typed objects
does not.

It does not check physics: it cannot tell whether currents obey Kirchhoff's laws or
whether a soft-switching claim is true.

## Reading a document

```python
import aipe_core

stress = aipe_core.load_component_stress("component-stress.json")   # validates first; validate=False skips it
for slot, switch in stress.switches():          # every position, already time-shifted
    print(slot.id, switch.current_rms(), switch.blocking_voltage)
    p_cond = switch.conduction_loss(lambda i, gate: r_on * i * i)   # W, any v(i, Tj) law
    p_sw = switch.switching_loss(lambda e: 0.0 if e.commutation == "soft" else e_off(e.voltage, e.current))
for slot, magnetic in stress.magnetics():
    print(slot.id, magnetic.volt_seconds_peak_to_peak(),
          {w.id: magnetic.winding_currents[w.id].rms() for w in slot.windings})
for slot, capacitor in stress.capacitors():
    print(slot.id, capacitor.current_rms(), capacitor.charge_ripple())
```

To evaluate a loss once per class instead of once per slot, iterate
`stress.switch_classes.items()` and multiply by `len(stress.members(class_id))`.

## Writing a document

A producer builds the typed objects and lets the package write the document, so that
both sides of the contract use the same code:

```python
from aipe_core import (ComponentStress, ConductionInterval, OperatingPoint, Provenance, Slot,
                       SwitchingEvent, SwitchStress, dump, validate)

provenance = Provenance("analytical", "ideal_switching", "aipe.electrical-design", "0.3.0")
switch = SwitchStress("class.switch", period, 400.0,
                      (ConductionInterval(0.0, t_on, i_valley, i_peak),),
                      (SwitchingEvent(0.0, "turn_on", 400.0, i_valley, "hard"),
                       SwitchingEvent(t_on, "turn_off", 400.0, i_peak, "hard")),
                      "current_direction", provenance)
stress = ComponentStress(id="stress.example", topology="buck", provenance=provenance,
                         operating_point=OperatingPoint("operating-point.example", switching_frequency=1 / period),
                         period=period, switching_periods=1, periodic=True,
                         switch_slots=(Slot("switch.high", "switch", "class.switch"),),
                         magnetic_slots=(), capacitor_slots=(),
                         switch_classes={"class.switch": switch}, magnetic_classes={}, capacitor_classes={})
assert validate(stress.to_dict()) == []     # once, at the interface
dump(stress, "component-stress.json")       # dump and dumps accept typed objects
```

`ComponentStress.from_dict(x.to_dict()) == x` always holds. For a document that was
read, `to_dict()` returns the same document, including descriptions, extensions,
record-level provenance and unknown slot kinds, with three normalisations: a
`time_shift` of zero, a `gate` column that is `on` throughout, and `periodic: true` are
not written because they are the defaults; numbers are written as floats. The example
files are already in this form, so reading and writing them gives the same bytes.
`StressSet.to_dict()` writes a member as a reference when it has a `document` artifact
(the member file is written separately) and embeds it otherwise.

## Limits of 0.2.0

- One operating point per document; several are a Component Stress Set.
- Steady state only: no start-up, fault or load-step transients.
- Switch voltage is given at events and as `blocking_voltage`, not as a waveform.
- No weight for repeated identical switching periods; document size grows with the ratio
  of switching to fundamental frequency (about 200 kB for 201 pulses per period).
- The contract is new. Field names may still change in 0.3 if adoption in the consumer
  repositories shows a gap; such a change will come with a migration function.
