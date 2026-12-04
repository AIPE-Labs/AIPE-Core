# Adopting Core 0.2.0

One section per repository. Each section is self-contained: what to depend on, what to
delete, what to add, and how to tell that it is done. Read
[component-stress.md](component-stress.md) for the meaning of every field.

Common to all repositories:

```toml
# pyproject.toml
dependencies = ["aipe-core[validation]>=0.2.2,<0.3"]          # from PyPI (0.2.2 and later)
# or, pinned to a tag without PyPI:
# dependencies = ["aipe-core[validation] @ git+https://github.com/AIPE-Labs/AIPE-Core@v0.2.2"]
```

```python
import aipe_core
errors = aipe_core.validate(document)                   # Engineering State or Component Stress
stress = aipe_core.load_component_stress(path)          # typed, validated
```

`aipe_core` is pure Python and needs Python 3.10 or newer. Without the `validation`
extra it has no dependency at all: documents load and the typed objects work, which is
what an embedded interpreter (for example FreeCAD's) needs. The extra adds
`jsonschema[format-nongpl]` for `validate()`; it brings `rpds-py`, a compiled package
with prebuilt wheels for the common platforms, and no GPL-licensed package. Calling
`validate()` without it raises an `ImportError` that names the extra.

Rules every consumer follows:

- Do not read `topology`. Iterate over the slots.
- Ignore slot kinds you do not know (`document.other_kinds`); later releases add kinds.
- The stress is that of a position. Paralleling devices or choosing a module is the
  consumer's decision: divide the position current yourself.
- Accept a Component Stress Set wherever you accept one document
  (`aipe_core.load_stress_set`): size on `worst(...)`, score on `weighted_mean(...)`.
- Validate once at your input boundary, not inside a loop
  (`load_component_stress(path, validate=False)` for data you produced yourself).
The documents to test against ship with the package (from 0.2.1), so a repository needs
no copy of them in its own fixtures:

```python
aipe_core.example_names()      # dab-10kw/component-stress, dab-10kw/component-stress-half-load,
                               # dab-10kw/component-stress-set, dab-10kw/engineering-state,
                               # inverter-100kw/component-stress
document = aipe_core.load_example("inverter-100kw/component-stress")           # a new dictionary
stress_set = aipe_core.load_stress_set(aipe_core.example_path("dab-10kw/component-stress-set"))
```

A consumer is done when the same code path handles both without reading `topology`.
`examples/consumers.py` in AIPE-Core shows a minimal version of each consumer.

The capability manifest (`aipe.yaml`) of a repository that has adopted Core 0.2 declares
`compatibility.core: "0.2.x"`; AIPE-Registry accepts that line from its v0.2.0. Core's
own manifest declares `0.2.x` from Core 0.2.1 (see the Registry section).

---

## AIPE-Electrical-Design (producer)

Today `dab_sps.analyse()` returns a DAB-specific report and `sample_waveforms()` returns
uniformly sampled channels. Add a producer of Component Stress next to them.

1. Depend on `aipe-core` as above.
2. Add `aipe_electrical.interfaces.component_stress` with one function per topology
   model, for example `dab_sps_component_stress(op) -> aipe_core.ComponentStress`. Build
   the typed objects and let Core write the document; do not assemble the dictionary by
   hand:

   ```python
   import aipe_core
   from aipe_core import ConductionInterval, SwitchingEvent, SwitchStress, Waveform

   def dab_sps_component_stress(op) -> aipe_core.ComponentStress:
       period, half, n = 1 / op.f_sw, 0.5 / op.f_sw, op.turns_ratio_np_ns
       points = breakpoints(op)                    # [(t, i_L)] from 0 to T, rising-edge origin
       t_phi, i0, i1 = points[1][0], points[0][1], points[1][1]
       provenance = aipe_core.Provenance("analytical", "ideal_switching", "aipe.electrical-design",
                                         __version__, MODEL_ID, tuple(report["assumptions"]))
       primary = SwitchStress(
           "class.primary-bridge-switch", period, op.v1,
           (ConductionInterval(0.0, t_phi, i0, i1), ConductionInterval(t_phi, half, i1, -i0)),
           (SwitchingEvent(0.0, "turn_on", op.v1, i0, "soft" if i0 < 0 else "hard"),
            SwitchingEvent(half, "turn_off", op.v1, -i0, "hard" if -i0 > 0 else "soft")),
           "current_direction", provenance)
       series_current = Waveform(tuple(t for t, _ in points), tuple(i for _, i in points), "A")
       ...                                         # secondary class, magnetics, capacitors, slots
       return aipe_core.ComponentStress(id=..., topology="dual-active-bridge", provenance=provenance,
                                        operating_point=aipe_core.OperatingPoint(...), period=period,
                                        switching_periods=1, periodic=True, switch_slots=..., ...)

   stress = dab_sps_component_stress(op)
   assert aipe_core.validate(stress.to_dict()) == []
   aipe_core.dump(stress, "component-stress.json")
   ```

   Downstream models in the same process take the object directly; several operating
   points go into an `aipe_core.StressSet`.
3. Build it from quantities the model already has:

   | Contract field | Source in `dab_sps` |
   | --- | --- |
   | `timeline.period`, `switching_periods: 1` | `1 / op.f_sw` |
   | Switch `conduction` intervals | `waveform_breakpoints_rising_edge_origin` (`t`, `i_L`): primary switch S1 carries `i_L` from 0 to T/2, secondary switch S5 carries `-n i_L` from `t_phi` to `t_phi + T/2` |
   | Switch `switching` events | `SwitchingCurrents`: `primary_switching_current` and `secondary_switching_current`; `commutation` from `*_zvs_current_direction_ok`; `commutation_basis: "current_direction"` (this is what `ZVS_EVIDENCE_LABEL` states) |
   | Slots | Eight switches in two symmetry classes, `time_shift` 0 or T/2; series inductor; transformer with `relative_turns` 1 and `1/n`; two port capacitors |
   | Magnetic `flux_linkage` | Integral of the winding voltage; state in `assumptions` where the series inductance sits |
   | Capacitor `current` | Bridge DC-side current minus its mean |
   | `provenance` | `method: analytical`, `fidelity: ideal_switching`, `model: MODEL_ID`, `assumptions: report["assumptions"]` |

   `examples/generators/dab_sps.py` in AIPE-Core is a 100-line reference of exactly this
   mapping (it writes the dictionary directly, to test the schema independently of the
   typed objects); its output must equal yours for the 10 kW benchmark to nine digits.
4. Add the three-phase two-level inverter model here (it is not part of Core).
   `examples/generators/three_phase_inverter.py` in AIPE-Core is a fixture, not a model
   to copy as a design tool, but its output is the reference shape: one switch class for
   six switches, timeline of one fundamental period, events per switching period.
5. Add a CLI entry (`aipe-electrical component-stress INPUT.json -o stress.json`).

Done when: both documents validate, the DAB document reproduces the benchmark values
(14.2857 A peak, 13.6775 A rms, switch rms 9.6715 A), and CI runs
`aipe-core validate` on them.

## Waveform reduction (AIPE-Simulation-Skills code, moving to AIPE-Electrical-Design)

`analyse_dab_dataset` writes `aipe-dab-waveform-summary/0.1`. Add a reduction of a
simulated dataset to Component Stress; keep the summary until its consumers have moved.

1. Input: the HDF5 dataset (`/time`, `/channels/i_S1`, `g_S1`, `v_ds_S1`, `i_L`, `i_s`,
   `v_tp`, ...) and the steady-state window the summary already finds.
2. Per switch: one conduction interval per pair of consecutive samples in which
   `|i| > threshold`, with `gate` from `g_<id>`; one event per gate edge, with the
   current sampled as today (`i_off` just before the falling edge, `i_on` just after the
   rising edge), `voltage` from `v_ds_after_turn_off` / `v_ds_before_turn_on`, and
   `commutation` from the measured `v_ds` at turn-on (`commutation_basis:
   "voltage_waveform"`), which is stronger than the current-direction rule.
3. The switch-to-leg tables in `dab/gating.py` (`LEG_OF`, `HIGH_SIDE`, `PRIMARY`,
   `LEG_CURRENT_SIGN`) become the `slots` list. Either write one class per switch (always
   correct for simulated data) or group symmetric switches and check that they agree.
4. Magnetics: winding currents from `i_L`, `i_s`; `flux_linkage` from the cumulative
   integral of `v_tp` with the mean removed (already computed for
   `flux_linkage_peak_to_peak`); `dc_bias_current` from `i_m_avg`.
5. Capacitors: the datasets have no capacitor current channel today. Add `i_c1`, `i_c2`
   to the ngspice deck, or derive them as port current minus bridge current.
6. `provenance`: `method: simulated`, `fidelity: detailed_switching`, the dataset as an
   artifact with its `sha256`. Do not write a document when the summary is not `valid`.
7. Time base: shift the window so that it starts at 0; `timeline.period` is the window
   length and `switching_periods` the number of cycles in it. Use `periodic: true` only
   when the steady-state check passed.

Done when: the document from the 10 kW run validates, and its switch rms currents agree
with the summary's `current_rms` to the last digit the summary prints.

## AIPE-Semiconductor-Database (device loss and screening)

`services/loss/dab.py` and `services/selection/dab.py` take a DAB summary. The loss
physics does not need the topology; only the input reading does.

1. Depend on `aipe-core`. Replace the input of the loss evaluator with
   `aipe_core.SwitchStress`:

   | Today (`SwitchStress` in `loss/stress.py`) | From `aipe_core.SwitchStress` |
   | --- | --- |
   | `current_rms`, `current_avg`, `current_peak_forward`, `current_peak_reverse`, `conduction_fraction` | Methods of the same names |
   | `waveform` (`time`, `current`, `gate`) for the mean of v(Tj, i) i | `conduction_loss(lambda i, gate: v(tj, i, gate) * i)`; `gate` distinguishes channel from dead-time diode conduction (your `gate_aware` policy) |
   | `turn_off_currents`, `blocking_voltages` | `[(e.current, e.voltage) for e in stress.events_of("turn_off")]` |
   | `turn_on_currents`, `zvs_turn_on` | `events_of("turn_on")`; soft when `e.commutation == "soft"` |
   | `periods`, `switching_frequency`, `events_per_period` | Not needed: `switching_loss(energy_of_event)` divides by the timeline period |
   | `v_ds_max` | `stress.blocking_voltage` |
   | `source` | `stress.provenance.method` and `.fidelity` |
   | `bridge` | `slot.group` (label only) |

2. Use the event voltage as the voltage axis of the Eon/Eoff tensors instead of the
   single `dc_bus_voltage` of the operating point.
3. New: `reverse_recovery` events. Evaluate Err / Qrr for them when the device has the
   data; report a coverage gap otherwise. The DAB example has none; the inverter example
   has about 97 per fundamental period.
4. Treat `commutation == "unknown"` as hard. When `commutation_basis` is
   `current_direction`, keep reporting Coss / Eoss coverage as today: the soft claim is
   then a necessary condition only.
5. Rename `DABLossEvaluator` to a topology-free name and keep the old name as an alias
   for one release. `stress_from_summary` stays as a reader of the old summary.
6. Screening: replace `bridges=("primary", "secondary")` and the port-voltage lookup by
   a loop over `document.switch_classes`. The voltage requirement is
   `stress.blocking_voltage`, the current requirement the class rms and peak. Report per
   class, with `len(document.members(class_id))` positions. The currents are position
   totals: when one device is not enough, screening may propose *n* in parallel or a
   module, dividing the current by *n* for the per-device loss. For a set, screen on the
   worst member and report efficiency on the weighted mean.
7. The junction temperature stays an argument of the evaluation; the electro-thermal
   loop belongs to AIPE-Thermal-Design.
8. Quantities: Core 0.2.0 accepts `C`, `J/K`, `V/s`, `A/s`, `1/s`
   (docs/conventions-comparison.md, proposal 1). Proposal 6 (artifact `size_bytes`,
   `role`) is in Core; proposals 2 to 5 and 7 are not in this release.

Done when: the loss CLI accepts a Component Stress file, gives the same loss for the DAB
document as for the equivalent summary, and runs on the inverter document unchanged.

## AIPE-Magnetics-Design (magnetics consumer; remove the private Core copy)

1. Delete the vendored Core: `integrations/aipe_core/schemas/v0.1.0/` and the
   re-implementation in `integrations/aipe_core/state.py`. Keep the module as a thin
   layer over the package so that call sites do not change:

   | Private function | Replace with |
   | --- | --- |
   | `validate_engineering_state(state)` | `aipe_core.validate_state(state)` |
   | `state_validator()`, `load_core_schemas()` | `aipe_core.validator("engineering-state", "0.1.0")` |
   | `core_schema_ids()` | `aipe_core.schema_base("0.1.0")` |
   | `load_state(path)` | `aipe_core.load(path)` |
   | `vendored_files()`, `verify_vendored_integrity()`, `VENDORED_SHA256`, `CORE_COMMIT` | Remove; the installed package version (`aipe_core.__version__`) is the pin |
   | `load_core_example()` | Keep one example file in your tests |

   Diagnostics are the same strings as before, so `test_core_roundtrip.py` can compare
   against `aipe_core` directly instead of a sibling checkout.
2. The manifest validator in `integrations/aipe_registry/manifest.py` is a copy of
   AIPE-Registry, not of Core. It is outside this release; the same approach applies
   once Registry is installable.
3. Add a waveform source for Component Stress. In `WaveformSourceSpec`, add
   `kind: "component_stress"` with `path` and `slot` (a magnetic slot id). Build
   `TransformerExcitation` from `aipe_core.MagneticStress`:

   | `TransformerExcitation` | From the contract |
   | --- | --- |
   | `frequency` | `1 / stress.period` (the repetition frequency, not always the switching frequency) |
   | `primary_current`, `secondary_current` | `magnetic.winding_currents[winding_id]`; `Waveform.time / period` and `.values` are the `PiecewiseLinear` points |
   | `flux_linkage` | `magnetic.flux_linkage` (already zero-mean, V*s) |
   | `magnetising_current` mean | `magnetic.dc_bias_current` |
   | `turns_ratio_target` | `slot.windings[k].relative_turns` |
   | `series_inductance_total`, target inductance | `slot.leakage_inductance`, `slot.inductance` |
   | `basis`, `assumptions` | `magnetic.provenance` |

4. Generalise the design entry from "DAB transformer" to "magnetic slot": the winding
   list comes from the slot, so an inductor (one winding) and a transformer use the same
   path. `dc_bias_current` is new information; use it for the saturation check.
5. For an inductor whose flux follows a low-frequency current (the inverter example),
   iGSE on the whole waveform with one global swing is not adequate. Split minor loops
   or state the limitation in the result; the contract gives the full trajectory.
6. Default labels such as `converter_topology="dual-active-bridge"` and
   `role="DAB isolation transformer"` should come from `document.topology` and the slot
   `description`.

Done when: the transformer design from `examples/dab-10kw/component-stress.json` equals
the design from the equivalent `kind="sps"` request, the inverter inductor slot is read
without error, and the repository has no copy of a Core schema.

## AIPE-Thermal-Design (thermal consumer)

`cases/dab_10kw.py` hard-codes currents, voltages and device names; `electrothermal.py`
is already topology-free (`LossFunction = Callable[[float], float]`).

1. Depend on `aipe-core`. Add `cases/from_component_stress.py` that builds the cooling
   problem from a document:
   - one `CoolingDevice` per switch slot, named by `slot.id`;
   - devices with the same `slot.group` share a heat sink (replaces the fixed
     `("S1".."S4")`, `("S5".."S8")` tuples and "one sink per bridge");
   - the loss model of a device is a closure over its `SwitchStress`:
     `lambda tj_C: device_loss(stress, device, tj_C + 273.15)`, which is the
     `LossFunction` signature `electrothermal.iterate` already takes.
2. `datasheet_default(...)` takes `i_rms_A`, `i_off_A`, `v_off_V`, `i_on_A`,
   `events_per_period`. Replace these arguments by the stress object: conduction from
   `stress.conduction_loss(...)`, switching from `stress.switching_loss(...)`. The
   constants `PRIMARY_I_RMS_A = 9.67`, `PRIMARY_I_OFF_A = 14.26` are then read from the
   document (9.6715 A and 14.2857 A in the analytical example).
3. New capability the DAB case could not show: junction-temperature ripple at the
   fundamental frequency. `stress.loss_profile(windows, power, energy)` gives the loss
   in time order over the period; drive the thermal impedance (Foster or Cauer) with it.
   For the DAB the profile is flat; for the inverter example it pulsates at 50 Hz.
   Temperatures in Core are kelvin; convert at the boundary.
4. Magnetic and capacitor losses are heat sources too: accept a
   `{slot_id: loss_W}` mapping from the magnetics and capacitor models and place it in
   the same network.
5. Keep `cases/dab_10kw.py` as a regression case; its numbers should be reproduced by
   the new path fed with the DAB document.

Done when: the electro-thermal iteration runs from either example document with no
topology-specific constant in the code path.

## AIPE-Workflows (orchestration)

1. Pin Core by installation, not by checkout. In `tools/ci/release-tags.json` set
   `AIPE-Core` to `v0.2.2` and its commit, add `aipe-core 0.2.2` to the distributions,
   and install it like the specialist repositories.
2. `engineering_state/state.py`: replace `find_core_dir` and the `importlib` loading of
   `scripts/validate.py` by `import aipe_core` and `aipe_core.validate_state(state)`.
   `--core` and `AIPE_CORE_DIR` are no longer needed. Until that change lands, the old
   code keeps working against a 0.2.0 checkout (see [migration-0.2.md](migration-0.2.md)).
3. The registry check of `releases/AIPE-Core/aipe.yaml`: Core 0.2.1 declares `0.2.x`,
   so pin the Registry release named in the Registry section together with it.
4. Pass one Component Stress file between tasks instead of DAB-specific values:

   | Adapter | Today | With Core 0.2.0 |
   | --- | --- | --- |
   | `electrical_design` | `n_ratio`, `l_total_H` | Also writes `component-stress.json` (analytical) |
   | `simulation_skills` | `summary_path`, `dataset`, per-switch dict | Also writes `component-stress.json` (simulated) |
   | `semiconductor_database` | `summary.json` + HDF5 into `dab-screen`, `dab-losses`; outputs `{bridge}_loss_W` | Stress file in; outputs keyed by symmetry class and slot id |
   | `magnetics_design` | HDF5 channel map `i_L`, `i_s`, `v_tp`, `i_m` | Stress file and a magnetic slot id |
   | `thermal_design` | `{bridge}_loss_W`, `devices_per_sink=4` | Stress file and device choice; groups from `slot.group` |

5. Produce one document per operating point of the workflow and a Component Stress Set
   over them (role and weight per member); pass the set between tasks. Record the set,
   or a single document, in the Engineering State (0.2.0) under `component_stress`:
   `{"id", "operating_point_ref", "document": {"uri", "media_type": "application/json", "sha256"}, "evidence_refs"}`.
   Migrate states with `aipe_core.migrate_state`.
6. The state extension `aipe.workflows.dab` can stay; new per-slot results should be
   keyed by slot id so that a second topology needs no new extension.

Done when: the DAB workflow passes with Core installed from the tag and no `--core`
argument, and the semiconductor, magnetics and thermal tasks read the same stress file.

## AIPE-Registry

AIPE-Registry v0.2.0 accepts the contract lines `0.1.x` and `0.2.x` in
`compatibility.core`, `compatibility.engineering_state` and dependency versions, and
records that a Core 0.2 release serves both lines.

Core's own manifest declares `core: "0.2.x"` and `engineering_state: "0.2.x"` from Core
0.2.1. This matters when a repository validates its manifest by handing the Registry
validator an explicit set of manifests, its own and Core's
(`python scripts/validate.py ../AIPE-Core/aipe.yaml aipe.yaml`): without a pinned release
the Registry reads the line Core declares.

- A repository on `0.2.x` passes against Core 0.2.1 with Registry v0.2.0 or newer.
- A repository still on `0.1.x` needs the Registry release in which a Core that declares
  `0.2.x` also serves `0.1.x` in this mode (v0.2.1). Pin Core 0.2.1 and that Registry
  release together.

## PCB, CAD and field-simulation repositories

Code that runs inside an embedded interpreter (FreeCAD) can install `aipe-core` without
the extra, or copy nothing at all and receive plain numbers: reading documents and the
typed objects need only the standard library.

These consume component choices rather than stress, but the slot list is what removes
their DAB wiring: iterate `document.switch_slots`, `magnetic_slots` and
`capacitor_slots` (ids, `group`, windings) instead of fixed names such as `S1..S8`, and
take per-slot losses and currents from the upstream results keyed by slot id. Peak and
rms currents for trace and busbar sizing are `SwitchStress.current_rms()`,
`Waveform.rms()` and `Waveform.peak()`.
