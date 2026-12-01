"""Component Stress: the two worked examples, the typed objects and the negative cases."""

import contextlib
import copy
import io
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "examples"), str(ROOT / "examples" / "generators")]

import common  # noqa: E402
import consumers  # noqa: E402
import dab_sps  # noqa: E402,F401
import generate  # noqa: E402
import three_phase_inverter as inverter  # noqa: E402

import aipe_core  # noqa: E402
from aipe_core import ComponentStress, ConductionInterval, SwitchingEvent, SwitchStress, Waveform  # noqa: E402
from aipe_core.cli import main as cli  # noqa: E402

DAB = ROOT / "examples/dab-10kw/component-stress.json"
INVERTER = ROOT / "examples/inverter-100kw/component-stress.json"
DAB_SET = ROOT / "examples/dab-10kw/component-stress-set.json"


class ExampleTests(unittest.TestCase):
    def test_committed_examples_are_what_the_generators_produce(self):
        self.assertEqual(len(generate.TARGETS), 4)
        for name, build in generate.TARGETS.items():
            with self.subTest(name=name):
                document = build()
                self.assertEqual(aipe_core.validate(document), [])
                self.assertEqual((ROOT / "examples" / name).read_text(encoding="utf-8"), aipe_core.dumps(document))
                self.assertEqual(aipe_core.loads(aipe_core.dumps(document)), document)

    def test_typed_objects_write_the_document_they_were_read_from(self):
        for name in generate.TARGETS:
            with self.subTest(name=name):
                path = ROOT / "examples" / name
                document = aipe_core.load(path)
                if document["kind"] == "component-stress-set":
                    typed = aipe_core.load_stress_set(path)
                    again = aipe_core.StressSet.from_dict(typed.to_dict(), lambda a: aipe_core.load(path.parent / a["uri"]))
                else:
                    typed = ComponentStress.from_dict(document)
                    again = ComponentStress.from_dict(typed.to_dict())
                self.assertEqual(typed.to_dict(), document)
                self.assertEqual(aipe_core.dumps(typed), path.read_text(encoding="utf-8"))  # same key order too
                self.assertEqual(again, typed)

    def test_to_dict_keeps_optional_content_and_states_its_normalisations(self):
        document = aipe_core.load(DAB)
        document["extensions"] = {"example.note": {"a": 1}}
        document["timeline"]["periodic"] = False
        document["provenance"]["artifacts"] = [{"uri": "waveforms.h5", "media_type": "application/x-hdf5"}]
        document["provenance"]["created_at"] = "2026-12-01T00:00:00Z"
        document["operating_point"]["ambient_temperature"] = {"value": 313.15, "unit": "K"}
        document["operating_point"]["extensions"] = {"example.op": {}}
        switch, magnetic, capacitor = (document["stress"][k][0] for k in ("switches", "magnetics", "capacitors"))
        switch["conduction"]["gate"] = ["off", "on"]
        switch["provenance"] = {"method": "simulated", "fidelity": "detailed_switching",
                                "producer": {"id": "tool.spice", "version": "1"}}
        switch["extensions"] = {"example.switch": {"b": 2}}
        magnetic["windings"][0]["flux_linkage"] = copy.deepcopy(magnetic["excitation"]["flux_linkage"])
        capacitor["voltage"]["ripple_peak_to_peak"] = {"value": 0.2, "unit": "V"}
        capacitor["current_spectrum"] = {"frequency": {"unit": "Hz", "values": [2e5]}, "rms": {"unit": "A", "values": [2.5]}}
        document["slots"]["capacitors"][0]["capacitance"] = {"value": 4e-5, "unit": "F"}
        document["slots"]["capacitors"][0]["extensions"] = {"example.slot": {}}
        document["slots"]["conductors"] = [{"id": "conductor.bus", "symmetry_class": "class.bus", "free": [1, 2]}]
        document["stress"]["conductors"] = [{"symmetry_class": "class.bus", "free": "form"}]
        self.assertEqual(aipe_core.validate(document), [])
        written = ComponentStress.from_dict(document).to_dict()
        self.assertEqual(written, document)
        self.assertEqual(aipe_core.validate(written), [])
        # the three normalisations: defaults are not written
        document["timeline"]["periodic"] = True
        document["slots"]["switches"][0]["time_shift"] = {"value": 0, "unit": "s"}
        switch["conduction"]["gate"] = ["on", "on"]
        written = ComponentStress.from_dict(document).to_dict()
        self.assertNotIn("periodic", written["timeline"])
        self.assertNotIn("time_shift", written["slots"]["switches"][0])
        self.assertNotIn("gate", written["stress"]["switches"][0]["conduction"])
        self.assertEqual(ComponentStress.from_dict(written), ComponentStress.from_dict(document))

    def test_a_producer_builds_typed_objects_and_writes_a_valid_document(self):
        period = 1e-5
        provenance = aipe_core.Provenance("analytical", "ideal_switching", "tool.example", "1.0")
        switch = SwitchStress(
            "class.switch", period, 400.0, (ConductionInterval(0.0, 4e-6, 0.0, 10.0),),
            (SwitchingEvent(0.0, "turn_on", 400.0, 0.0, "hard"), SwitchingEvent(4e-6, "turn_off", 400.0, 10.0, "hard")),
            "current_direction", provenance)
        current = Waveform((0.0, 4e-6, period), (0.0, 10.0, 0.0), "A")
        inductor = aipe_core.MagneticStress(
            "class.inductor", period, {"winding.main": current}, "winding.main",
            Waveform(current.time, tuple(1e-4 * (i - current.mean()) for i in current.values), "V*s"),
            current.mean(), provenance)
        stress = ComponentStress(
            id="stress.example", topology="buck", provenance=provenance, period=period, switching_periods=1,
            periodic=True, operating_point=aipe_core.OperatingPoint("operating-point.example", switching_frequency=1e5),
            switch_slots=(aipe_core.Slot("switch.high", "switch", "class.switch"),),
            magnetic_slots=(aipe_core.Slot("magnetic.inductor", "magnetic", "class.inductor", kind="inductor",
                                           windings=(aipe_core.Winding("winding.main"),), inductance=1e-4),),
            capacitor_slots=(), switch_classes={"class.switch": switch},
            magnetic_classes={"class.inductor": inductor}, capacitor_classes={})
        self.assertEqual(aipe_core.validate(stress.to_dict()), [])
        self.assertEqual(ComponentStress.from_dict(aipe_core.loads(aipe_core.dumps(stress))), stress)
        embedded = aipe_core.StressSet("stress-set.example", (aipe_core.StressSetMember("member.a", "rated", stress, 1.0),), "time")
        self.assertEqual(aipe_core.validate(embedded.to_dict()), [])
        self.assertEqual(aipe_core.StressSet.from_dict(embedded.to_dict()), embedded)
        with tempfile.TemporaryDirectory() as temp:
            aipe_core.dump(stress, Path(temp) / "stress.json")
            self.assertEqual(aipe_core.load_component_stress(Path(temp) / "stress.json"), stress)

    def test_dab_reproduces_the_electrical_design_benchmark(self):
        # AIPE-Electrical-Design docs/models.md: phi 22.5 deg, 100/7 A peak, 13.6775 A rms, 12.5 A and 25 A DC.
        stress = aipe_core.load_component_stress(DAB)
        self.assertEqual((stress.period, stress.switching_periods), (1e-5, 1))
        series = stress.magnetic_classes["class.series-inductor"].winding_currents["winding.series-inductor"]
        self.assertAlmostEqual(series.peak(), 100 / 7, places=6)
        self.assertAlmostEqual(series.rms(), 13.6775, places=4)
        self.assertAlmostEqual(series.time[1], 1e-5 / 16, places=14)  # t_phi = T/16
        primary = stress.switch_classes["class.primary-bridge-switch"]
        secondary = stress.switch_classes["class.secondary-bridge-switch"]
        self.assertAlmostEqual(primary.current_rms(), 13.6775 / math.sqrt(2), places=4)
        self.assertAlmostEqual(primary.current_avg(), 12.5 / 2, places=6)
        self.assertAlmostEqual(secondary.current_avg(), -25 / 2, places=6)  # rectifying: mostly reverse conduction
        for record, voltage, current in ((primary, 800, 100 / 7), (secondary, 400, 200 / 7)):
            on, off = record.events
            self.assertEqual((on.kind, on.commutation, off.kind, off.commutation),
                             ("turn_on", "soft", "turn_off", "hard"))
            self.assertAlmostEqual(on.current, -current, places=6)
            self.assertAlmostEqual(off.current, current, places=6)
            self.assertEqual((on.voltage, record.blocking_voltage), (voltage, voltage))
            self.assertAlmostEqual(record.event_rate("turn_off", "hard"), 1e5, places=3)
        transformer = stress.magnetic_classes["class.transformer"]
        self.assertAlmostEqual(transformer.volt_seconds_peak_to_peak(), 800 * 5e-6, places=12)
        self.assertAlmostEqual(transformer.winding_currents["winding.secondary"].rms(), 2 * 13.6775, places=3)
        self.assertEqual([len(list(x)) for x in (stress.switches(), stress.magnetics(), stress.capacitors())],
                         [8, 2, 2])

    def test_inverter_matches_closed_forms(self):
        stress = aipe_core.load_component_stress(INVERTER)
        self.assertEqual((stress.period, stress.switching_periods), (0.02, 201))
        self.assertEqual(stress.operating_point.output_frequency, 50)
        peak, m, pf = inverter.I_PEAK, inverter.MODULATION, inverter.POWER_FACTOR
        current = stress.magnetic_classes["class.phase-inductor"].winding_currents["winding.phase-inductor"]
        (_, fundamental_rms, phase), = current.harmonics([1])
        self.assertAlmostEqual(fundamental_rms * math.sqrt(2) / peak, 1, places=3)
        self.assertAlmostEqual(phase, -inverter.PHI, places=3)
        self.assertAlmostEqual(current.mean(), 0, places=5)
        switch = stress.switch_classes["class.bridge-switch"]
        # a position carries the phase current half of the time: rms = peak / 2 plus ripple
        self.assertAlmostEqual(switch.current_rms() / (peak / 2), 1, delta=0.01)
        # forward part, the classical sinusoidal-PWM expression
        forward = math.sqrt(switch.conduction_loss(lambda i, gate: i * i if i > 0 else 0.0))
        self.assertAlmostEqual(forward / (peak * math.sqrt(1 / 8 + m * pf / (3 * math.pi))), 1, delta=0.01)
        # three high-side switches together carry the DC-link current P / V_dc
        self.assertAlmostEqual(3 * switch.current_avg(), 100e3 / 800, delta=0.05)
        self.assertEqual(len(switch.events_of("turn_on")), 201)
        self.assertEqual(len(switch.events_of("turn_off", "hard")) + len(switch.events_of("reverse_recovery")), 201)
        # DC-link capacitor rms current of a two-level inverter (Kolar and Round, 2006)
        kolar = peak / math.sqrt(2) * math.sqrt(
            2 * m * (math.sqrt(3) / (4 * math.pi) + pf ** 2 * (math.sqrt(3) / math.pi - 9 * m / 16)))
        capacitor = stress.capacitor_classes["class.dc-link-capacitor"]
        self.assertAlmostEqual(capacitor.current_rms() / kolar, 1, delta=0.02)
        strongest = max(capacitor.current_spectrum(1200), key=lambda item: item[1])
        self.assertAlmostEqual(strongest[0], 2 * inverter.F_SW)

    def test_symmetry_classes_reproduce_every_inverter_switch(self):
        """Phase B and C high side and the phase A low side, built directly, equal the shifted class record."""
        document = aipe_core.load_component_stress(INVERTER)
        solution = inverter.solve()
        windows, instants, _, currents = solution
        period = inverter.PERIOD

        def direct(pieces):
            record = common.switch_record("class.x", inverter.V_DC, pieces, "direct")
            return SwitchStress.from_dict(record, period, document.provenance)

        low = []  # low side of phase A: on between the high-side windows, carries -i_a
        edges = [0.0] + [t for window in windows[0] for t in window] + [period]
        index = {t: k for k, t in enumerate(instants)}
        for t0, t1 in zip(edges[::2], edges[1::2]):
            low.append([(instants[k], -currents[0][k], instants[k + 1], -currents[0][k + 1])
                        for k in range(index[t0], index[t1])])
        cases = {"switch.b-high": direct(inverter.high_side_windows(1, solution)),
                 "switch.c-high": direct(inverter.high_side_windows(2, solution)),
                 "switch.a-low": direct(low)}
        seen = dict((slot.id, stress) for slot, stress in document.switches())
        device = consumers.PARTS["stress.inverter-100kw-nominal"]["switch"]
        for name, expected in cases.items():
            with self.subTest(slot=name):
                actual = seen[name]
                self.assertAlmostEqual(actual.current_rms(), expected.current_rms(), delta=0.02)
                self.assertAlmostEqual(actual.current_avg(), expected.current_avg(), delta=0.02)
                a = actual.loss_profile(12, device.conduction_power(400), device.event_energy(400))
                b = expected.loss_profile(12, device.conduction_power(400), device.event_energy(400))
                for x, y in zip(a, b):
                    self.assertAlmostEqual(x, y, delta=0.02 * max(b))


class ConsumerTests(unittest.TestCase):
    """The acceptance sentence: four component models work from Core objects alone."""

    def test_the_same_models_run_on_both_topologies(self):
        for path in (DAB, INVERTER):
            with self.subTest(path=path.parent.name):
                results = consumers.report(str(path))
                self.assertTrue(all(math.isfinite(v) and v >= 0 for row in results.values() for v in row.values()))
                document = aipe_core.load(path)
                document["topology"] = "something-the-models-never-heard-of"
                with tempfile.TemporaryDirectory() as temp:
                    other = Path(temp) / "renamed.json"
                    aipe_core.dump(document, other)
                    self.assertEqual(consumers.report(str(other)), results)

    def test_consumers_do_not_read_the_topology(self):
        source = (ROOT / "examples/consumers.py").read_text(encoding="utf-8")
        self.assertNotIn(".topology", source)
        models = source.split("# ---------------------------------------------------------------- demonstration")[0]
        models = models.split("from __future__", 1)[1]  # the code of the four models, without the module docstring
        for word in ("dab", "inverter", "bridge", "three-phase"):
            self.assertNotIn(word, models.lower())

    def test_time_order_matters_only_for_the_inverter(self):
        dab = consumers.report(str(DAB))
        inv = consumers.report(str(INVERTER))
        self.assertLess(dab["switch.s1"]["tj_ripple_K"], 0.01)  # one switching period: no thermal ripple
        self.assertGreater(inv["switch.a-high"]["tj_ripple_K"], 1.0)  # 50 Hz loss pulsation
        self.assertAlmostEqual(dab["switch.s1"]["total_W"], dab["switch.s2"]["total_W"], places=9)
        self.assertAlmostEqual(inv["switch.a-high"]["total_W"], inv["switch.c-low"]["total_W"], places=6)

    def test_histogram_view_loses_time_but_keeps_the_event_count(self):
        switch = aipe_core.load_component_stress(INVERTER).switch_classes["class.bridge-switch"]
        histogram = switch.event_histogram(8)
        self.assertAlmostEqual(sum(row["events_per_second"] for row in histogram) * switch.period, len(switch.events))
        self.assertFalse(any("time" in row for row in histogram))


class StressSetTests(unittest.TestCase):
    def setUp(self):
        self.document = aipe_core.load(DAB_SET)

    def assertInvalid(self, text):
        errors = aipe_core.validate(self.document)
        self.assertTrue(any(text in error for error in errors), errors)

    def test_sizing_on_the_worst_member_and_scoring_on_the_weighted_mean(self):
        stress_set = aipe_core.load_stress_set(DAB_SET)
        self.assertEqual([(m.id, m.role, m.weight) for m in stress_set.members],
                         [("member.rated", "rated", 0.3), ("member.half-load", "partial_load", 0.7)])
        self.assertEqual(stress_set.weight_basis, "time")

        def primary_rms(stress):
            return stress.switch_classes["class.primary-bridge-switch"].current_rms()

        rated, half = (primary_rms(m.stress) for m in stress_set.members)
        self.assertLess(half, rated)
        self.assertAlmostEqual(stress_set.weighted_mean(primary_rms), 0.3 * rated + 0.7 * half)
        member, value = stress_set.worst(primary_rms)
        self.assertEqual((member.id, value), ("member.rated", rated))
        self.assertIs(stress_set.member("partial_load"), stress_set.members[1])
        self.assertEqual(stress_set.members[1].stress.operating_point.output_power, 5000)

    def test_members_can_be_embedded(self):
        with self.assertRaises(ValueError):
            aipe_core.StressSet.from_dict(self.document)  # references need a resolver
        for member in self.document["members"]:
            member["stress"] = aipe_core.load(DAB_SET.parent / member.pop("document")["uri"])
        self.assertEqual(aipe_core.validate(self.document), [])
        self.assertEqual(len(aipe_core.StressSet.from_dict(self.document).members), 2)
        self.document["members"][1]["stress"]["timeline"]["switching_periods"] = 2
        self.assertInvalid("$.members[1].stress: $.timeline")

    def test_negative_cases(self):
        self.document["members"][1]["id"] = "member.rated"
        self.assertInvalid("Duplicate member id")
        del self.document["weight_basis"]
        self.assertInvalid("weight_basis is required")
        self.document["weight_basis"] = "time"
        for member in self.document["members"]:
            member["weight"] = 0
        self.assertInvalid("must not all be zero")
        self.document["members"][0]["role"] = "favourite"
        self.assertInvalid("is not one of")
        self.document["members"][0]["role"] = "rated"
        self.document["members"][0]["stress"] = aipe_core.load(DAB)
        self.assertInvalid("valid under each of")  # embedded and referenced at once
        del self.document["members"][0]["document"], self.document["members"][0]["stress"]
        self.assertInvalid("valid under any of")

    def test_weights_are_optional(self):
        for member in self.document["members"]:
            del member["weight"]
        del self.document["weight_basis"]
        self.assertEqual(aipe_core.validate(self.document), [])
        stress_set = aipe_core.StressSet.from_dict(self.document, lambda a: aipe_core.load(DAB_SET.parent / a["uri"]))
        with self.assertRaises(ValueError):
            stress_set.weighted_mean(lambda stress: 1.0)


class ExtensibilityTests(unittest.TestCase):
    def setUp(self):
        self.document = aipe_core.load(DAB)

    def test_unknown_slot_kinds_are_carried_and_ignored(self):
        before = consumers.report(str(DAB))
        self.document["slots"]["conductors"] = [
            {"id": "conductor.dc-bus", "symmetry_class": "class.dc-bus", "anything": {"a later release": "defines"}}]
        self.document["stress"]["conductors"] = [{"symmetry_class": "class.dc-bus", "current_rms": {"value": 13, "unit": "A"}}]
        self.assertEqual(aipe_core.validate(self.document), [])
        typed = ComponentStress.from_dict(self.document)
        self.assertEqual(list(typed.other_kinds), ["conductors"])
        self.assertEqual(typed.other_kinds["conductors"]["slots"][0]["id"], "conductor.dc-bus")
        self.assertEqual(len(list(typed.switches())), 8)
        with tempfile.TemporaryDirectory() as temp:
            aipe_core.dump(self.document, Path(temp) / "extended.json")
            self.assertEqual(consumers.report(str(Path(temp) / "extended.json")), before)
        self.document["stress"]["conductors"] = []
        self.assertTrue(any("class.dc-bus needs exactly one" in e for e in aipe_core.validate(self.document)))
        self.document["slots"]["conductors"][0]["id"] = "switch.s1"
        self.assertTrue(any("Duplicate slot id" in e for e in aipe_core.validate(self.document)))
        self.document["slots"]["Bad Kind"] = []
        self.assertTrue(aipe_core.validate(self.document))

    def test_flux_linkage_may_be_given_per_winding(self):
        record = self.document["stress"]["magnetics"][1]
        flux = copy.deepcopy(record["excitation"]["flux_linkage"])
        flux["value"]["values"] = [0.5 * v for v in flux["value"]["values"]]
        record["windings"][1]["flux_linkage"] = flux
        self.assertEqual(aipe_core.validate(self.document), [])
        typed = ComponentStress.from_dict(self.document).magnetic_classes["class.transformer"]
        self.assertEqual(list(typed.winding_flux_linkages), ["winding.secondary"])
        self.assertAlmostEqual(typed.winding_flux_linkages["winding.secondary"].peak_to_peak(), 0.002)
        self.assertEqual(list(typed.shifted(1e-6).winding_flux_linkages), ["winding.secondary"])
        flux["value"]["values"][0] += 1e-3
        self.assertTrue(any("windings[1].flux_linkage: mean must be zero" in e for e in aipe_core.validate(self.document)))

    def test_typed_objects_are_built_in_memory_without_a_document(self):
        provenance = aipe_core.Provenance("analytical", "ideal_switching", "tool.optimiser", "1")
        stress = SwitchStress(
            "class.x", 1e-5, 800.0,
            (ConductionInterval(0.0, 5e-6, -10.0, 10.0),),
            (SwitchingEvent(0.0, "turn_on", 800.0, -10.0, "soft"), SwitchingEvent(5e-6, "turn_off", 800.0, 10.0, "hard")),
            "current_direction", provenance)
        self.assertAlmostEqual(stress.current_rms(), 10 / math.sqrt(6))
        self.assertAlmostEqual(stress.switching_loss(lambda e: 0.0 if e.commutation == "soft" else 1e-4), 10.0)

    def test_reading_works_without_jsonschema_and_validation_says_what_to_install(self):
        code = (
            "import sys\n"
            "sys.modules['jsonschema'] = None\n"  # makes 'import jsonschema' raise ImportError
            "import aipe_core\n"
            f"stress = aipe_core.load_component_stress({str(INVERTER)!r}, validate=False)\n"
            "assert round(stress.switch_classes['class.bridge-switch'].current_rms()) == 114\n"
            f"stress_set = aipe_core.load_stress_set({str(DAB_SET)!r}, validate=False)\n"
            "assert len(stress_set.members) == 2\n"
            "aipe_core.migrate_state({'schema_version': '0.1.0'})\n"
            "try:\n"
            "    aipe_core.validate({'kind': 'component-stress'})\n"
            "except ImportError as error:\n"
            "    assert 'aipe-core[validation]' in str(error), error\n"
            "    print('clear message')\n")
        result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                                env={"PYTHONPATH": str(ROOT / "src")})
        self.assertEqual((result.returncode, result.stdout.strip()), (0, "clear message"), result.stderr)


class WaveformTests(unittest.TestCase):
    def test_reductions_of_a_triangle_and_a_square(self):
        triangle = Waveform((0.0, 0.25, 0.75, 1.0), (0.0, 1.0, -1.0, 0.0), "A")
        self.assertAlmostEqual(triangle.rms(), 1 / math.sqrt(3))
        self.assertAlmostEqual(triangle.mean(), 0)
        self.assertEqual((triangle.peak(), triangle.peak_to_peak()), (1.0, 2.0))
        self.assertAlmostEqual(triangle.at(0.125), 0.5)
        self.assertAlmostEqual(triangle.average_of(lambda x: x ** 4), 1 / 5)
        square = Waveform((0.0, 0.5, 0.5, 1.0), (1.0, 1.0, -1.0, -1.0), "A")
        for (frequency, rms, _), n in zip(square.harmonics([1, 2, 3]), (1, 2, 3)):
            self.assertAlmostEqual(frequency, n)
            self.assertAlmostEqual(rms, 0 if n == 2 else 4 / (math.pi * n) / math.sqrt(2))
        self.assertAlmostEqual(square.integral_peak_to_peak(), 0.5)
        self.assertEqual(square.harmonics([0])[0][1], 0)

    def test_shift_keeps_the_waveform(self):
        wave = Waveform((0.0, 0.2, 0.2, 0.7, 1.0), (0.0, 2.0, -1.0, 3.0, 0.0), "V")
        moved = wave.shifted(0.35)
        self.assertAlmostEqual(moved.rms(), wave.rms())
        self.assertAlmostEqual(moved.mean(), wave.mean())
        for t in (0.05, 0.3, 0.5, 0.9):
            self.assertAlmostEqual(moved.at(t + 0.35), wave.at(t))
        self.assertIs(wave.shifted(1.0), wave)
        for document in (DAB, INVERTER):  # every delay used by the examples, and awkward ones
            typed = aipe_core.load_component_stress(document, validate=False)
            for _, magnetic in typed.magnetics():
                current = next(iter(magnetic.winding_currents.values()))
                for fraction in (1e-6 / typed.period, 1 / 3, 0.1, 0.7, 1 - 1e-12):
                    self.assertAlmostEqual(current.shifted(fraction * typed.period).rms(), current.rms(), places=6)
        self.assertEqual(Waveform.from_dict(wave.to_dict()), wave)
        for bad in (((0.0, 1.0), (1.0,)), ((0.1, 1.0), (0.0, 0.0)), ((0.0, 0.5, 0.2, 1.0), (0, 0, 0, 0))):
            with self.assertRaises(ValueError):
                Waveform(bad[0], bad[1], "A")

    def test_switch_shift_keeps_loss_and_rotates_the_profile(self):
        switch = aipe_core.load_component_stress(DAB).switch_classes["class.secondary-bridge-switch"]
        moved = switch.shifted(switch.period * 0.75)  # wraps an interval around the period end
        self.assertAlmostEqual(moved.current_rms(), switch.current_rms())
        self.assertAlmostEqual(moved.current_avg(), switch.current_avg())
        self.assertAlmostEqual(sum(x.duration for x in moved.intervals), switch.period / 2)
        power, energy = (lambda i, gate: abs(i)), (lambda event: 1.0)
        a, b = switch.loss_profile(4, power, energy), moved.loss_profile(4, power, energy)
        for k in range(4):
            self.assertAlmostEqual(b[(k + 3) % 4], a[k], delta=1e-6 * max(a))


class NegativeTests(unittest.TestCase):
    def setUp(self):
        self.document = aipe_core.load(DAB)
        self.stress = self.document["stress"]

    def assertInvalid(self, text):
        errors = aipe_core.validate(self.document)
        self.assertTrue(any(text in error for error in errors), errors)

    def test_structure(self):
        self.document["typo"] = 1
        self.assertInvalid("Additional properties")
        del self.document["typo"]
        self.document["schema_version"] = "0.1.0"
        self.assertInvalid("0.2.0")

    def test_units_are_fixed_per_column(self):
        self.stress["switches"][0]["conduction"]["i_start"]["unit"] = "mA"
        self.assertInvalid("'A' was expected")

    def test_non_finite_number(self):
        self.stress["switches"][0]["blocking_voltage"]["value"] = float("nan")
        self.assertInvalid("finite")

    def test_provenance_is_required_and_closed(self):
        self.document["provenance"]["method"] = "guessed"
        self.assertInvalid("is not one of")
        del self.document["provenance"]["fidelity"]
        self.assertInvalid("required property")

    def test_columns_must_have_equal_length(self):
        self.stress["switches"][0]["switching"]["kind"].append("turn_on")
        self.assertInvalid("columns differ in length")

    def test_intervals_must_be_ordered_and_inside_the_period(self):
        self.stress["switches"][0]["conduction"]["t_end"]["values"][0] = 4e-6
        self.assertInvalid("overlaps")
        self.stress["switches"][0]["conduction"]["t_end"]["values"][1] = 2e-5
        self.assertInvalid("t_start < t_end <= period")

    def test_events(self):
        self.stress["switches"][0]["switching"]["voltage"]["values"][0] = 900
        self.assertInvalid("exceeds blocking_voltage")
        self.stress["switches"][0]["switching"]["time"]["values"][0] = 9e-6
        self.assertInvalid("time order")

    def test_every_class_needs_exactly_one_record(self):
        record = self.stress["switches"].pop()
        self.assertInvalid("needs exactly one stress record, found 0")
        self.stress["switches"] += [record, copy.deepcopy(record)]
        self.assertInvalid("found 2")
        self.stress["switches"].pop()
        self.stress["capacitors"][0]["symmetry_class"] = "class.unused"
        self.assertInvalid("no slot uses symmetry class class.unused")

    def test_slots(self):
        self.document["slots"]["switches"][1]["id"] = "switch.s1"
        self.assertInvalid("Duplicate slot id")
        self.document["slots"]["switches"][2]["time_shift"]["value"] = 1e-5
        self.assertInvalid("time_shift")

    def test_waveforms_span_the_timeline(self):
        wave = self.stress["capacitors"][0]["current"]
        wave["time"]["values"][-1] = 9e-6
        self.assertInvalid("from 0 to the timeline period")
        wave["time"]["values"][1] = 9.5e-6
        self.assertInvalid("non-decreasing")

    def test_flux_linkage_has_zero_mean(self):
        values = self.stress["magnetics"][1]["excitation"]["flux_linkage"]["value"]["values"]
        values[:] = [v + 1e-3 for v in values]
        self.assertInvalid("mean must be zero")

    def test_windings_match_the_slot(self):
        self.stress["magnetics"][1]["windings"].pop()
        self.assertInvalid("do not match the slot windings")
        self.stress["magnetics"][0]["excitation"]["reference_winding"] = "winding.other"
        self.assertInvalid("unknown reference winding")

    def test_timeline_is_consistent_with_the_operating_point(self):
        self.document["timeline"]["switching_periods"] = 2
        self.assertInvalid("differs from switching_periods")
        other = aipe_core.load(INVERTER)
        other["operating_point"]["output_frequency"]["value"] = 60
        self.assertTrue(any("whole periods" in e for e in aipe_core.validate(other)))
        other["timeline"]["periodic"] = False
        self.assertFalse(any("whole periods" in e for e in aipe_core.validate(other)))

    def test_capacitor_needs_a_current(self):
        del self.stress["capacitors"][0]["current"]
        self.assertInvalid("not valid under any of the given schemas")
        self.stress["capacitors"][0]["current_spectrum"] = {
            "frequency": {"unit": "Hz", "values": [2e5, 4e5]}, "rms": {"unit": "A", "values": [3.0, 4.0]}}
        self.assertEqual(aipe_core.validate(self.document), [])
        capacitor = ComponentStress.from_dict(self.document).capacitor_classes["class.port1-capacitor"]
        self.assertAlmostEqual(capacitor.current_rms(), 5.0)
        self.assertIsNone(capacitor.charge_ripple())

    def test_record_level_provenance_overrides_the_document(self):
        self.stress["switches"][0]["provenance"] = {
            "method": "simulated", "fidelity": "detailed_switching", "producer": {"id": "tool.spice", "version": "1"}}
        self.assertEqual(aipe_core.validate(self.document), [])
        typed = ComponentStress.from_dict(self.document)
        self.assertEqual(typed.switch_classes["class.primary-bridge-switch"].provenance.method, "simulated")
        self.assertEqual(typed.switch_classes["class.secondary-bridge-switch"].provenance.method, "analytical")

    def test_loading_an_invalid_file_raises_with_all_diagnostics(self):
        self.document["timeline"]["switching_periods"] = 3
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "bad.json"
            aipe_core.dump(self.document, path)
            with self.assertRaises(aipe_core.ValidationError) as caught:
                aipe_core.load_component_stress(path)
            self.assertEqual(len(caught.exception.errors), 1)
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(cli(["validate", str(path), str(DAB)]), 1)
            self.assertIn("FAIL", output.getvalue())
            self.assertIn("PASS", output.getvalue())


class CommandLineTests(unittest.TestCase):
    def test_validate_and_migrate(self):
        state = ROOT / "examples/dab-10kw/engineering-state.json"
        with contextlib.redirect_stdout(io.StringIO()) as output, tempfile.TemporaryDirectory() as temp:
            self.assertEqual(cli(["validate", str(state), str(DAB), str(INVERTER)]), 0)
            target = Path(temp) / "state-0.2.json"
            self.assertEqual(cli(["migrate", str(state), str(target)]), 0)
            self.assertEqual(aipe_core.load(target)["schema_version"], "0.2.0")
        self.assertEqual(output.getvalue().count("PASS"), 4)
        self.assertIn("component stress", output.getvalue())


if __name__ == "__main__":
    unittest.main()
