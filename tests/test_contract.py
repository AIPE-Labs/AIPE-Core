"""Engineering State checks, run through the path-based entry point that Core 0.1 callers use."""

import copy
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.validate import ROOT, load_json, state_validator, validate_state

import aipe_core


class EngineeringStateTests(unittest.TestCase):
    """The 0.1.0 example and, in the subclass, its 0.2.0 migration obey the same rules."""

    version = "0.1.0"

    def setUp(self):
        self.state = load_json(ROOT / "examples/dab-10kw/engineering-state.json")
        self.assertEqual(self.state["schema_version"], "0.1.0")
        if self.version != "0.1.0":
            self.state = aipe_core.migrate_state(self.state)

    def assertInvalid(self, text=None):
        errors = validate_state(self.state)
        self.assertTrue(errors)
        if text:
            self.assertTrue(any(text in error for error in errors), errors)

    def test_example_passes_with_network_disabled(self):
        with patch.object(socket, "socket", side_effect=AssertionError("network forbidden")):
            self.assertEqual(validate_state(self.state), [])

    def test_schema_documents_are_valid(self):
        self.assertIsNotNone(state_validator())

    def test_missing_top_level_domain_is_rejected(self):
        del self.state["thermal"]
        self.assertInvalid("required property")

    def test_unknown_top_level_and_domain_fields_are_rejected(self):
        for obj in [self.state, self.state["requirements"], self.state["project"]]:
            with self.subTest(obj=obj):
                obj["typo"] = 1
                self.assertInvalid("Additional properties")
                del obj["typo"]

    def test_quantity_requires_explicit_si_units(self):
        self.state["requirements"]["nominal_power"] = 10000
        self.assertInvalid("object")
        self.state["requirements"]["nominal_power"] = {"value": 10, "unit": "kW"}
        self.assertInvalid("W")

    def test_wrong_physical_dimension_is_rejected(self):
        self.state["requirements"]["input_voltage"]["unit"] = "W"
        self.assertInvalid("V")

    def test_negative_frequency_is_rejected(self):
        self.state["requirements"]["switching_frequency"]["value"] = -1
        self.assertInvalid()

    def test_non_finite_host_values_are_rejected(self):
        self.state["requirements"]["nominal_power"]["value"] = float("inf")
        self.assertInvalid("finite")

    def test_invalid_date_and_version_are_rejected(self):
        self.state["project"]["created_at"] = "2026-99-99"
        self.assertInvalid("date-time")
        self.state["schema_version"] = "1.0.0"
        self.assertInvalid("was expected")

    def test_namespaced_extensions_are_allowed(self):
        self.state["extensions"] = {"example.custom": {"independent_domain": 3}}
        self.assertEqual(validate_state(self.state), [])
        self.state["extensions"] = {"typo": {}}
        self.assertInvalid()

    def test_missing_evidence_reference_is_rejected(self):
        self.state["requirements"]["evidence_refs"] = ["evidence.missing"]
        self.assertInvalid("unknown evidence")

    def test_quantities_need_evidence(self):
        self.state["requirements"]["evidence_refs"] = []
        self.assertInvalid("require evidence_refs")

    def test_duplicate_ids_are_rejected(self):
        self.state["evidence"].append(copy.deepcopy(self.state["evidence"][0]))
        self.assertInvalid("Duplicate entity id")

    def test_provenance_cycle_is_rejected(self):
        self.state["evidence"][0]["provenance"]["inputs"] = ["evidence.design-brief"]
        self.assertInvalid("Cyclic")

    def test_rejected_evidence_cannot_support_state(self):
        self.state["evidence"][0]["review_status"] = "rejected"
        self.assertInvalid("rejected evidence")

    def test_measurement_requires_artifact_and_tool(self):
        self.state["evidence"][0]["kind"] = "measurement"
        self.assertInvalid()

    def test_analytical_result_requires_inputs(self):
        self.state["evidence"][0]["kind"] = "analytical"
        self.assertInvalid()

    def test_cannot_promote_assumption_to_measured(self):
        self.state["validation"]["status"] = "measured"
        self.state["validation"]["checks"] = [{
            "id": "check.measurement", "kind": "measurement", "status": "pass",
            "description": "Unsupported measurement claim", "evidence_refs": ["evidence.design-brief"]}]
        self.assertInvalid("matching evidence")

    def test_validation_status_requires_corresponding_check(self):
        self.state["validation"]["status"] = "schema_validated"
        self.assertInvalid("passing schema check")

    def test_failed_check_cannot_have_successful_overall_status(self):
        self.state["validation"]["checks"] = [{"id": "check.failure", "kind": "schema",
            "status": "fail", "description": "Failure", "evidence_refs": []}]
        self.assertInvalid("Failed checks")

    def test_completed_simulation_needs_a_run(self):
        self.state["simulation"]["status"] = "completed"
        self.assertInvalid("matching run")

    def test_completed_run_requires_matching_evidence_and_operating_point(self):
        self.state["simulation"] = {"status": "completed", "evidence_refs": [], "runs": [{
            "id": "run.example", "status": "completed", "tool": {"id": "tool.example", "version": "1"},
            "model": {"uri": "example.json", "media_type": "application/json"},
            "outputs": [], "operating_point_ref": "operating-point.missing", "evidence_refs": []}]}
        self.assertInvalid("unknown operating point")
        self.assertInvalid("completed simulation requires")

    def test_json_loader_rejects_duplicate_keys_and_nonstandard_numbers(self):
        for content in ['{"id": 1, "id": 2}', '{"value": NaN}', '{"value": Infinity}']:
            with self.subTest(content=content), tempfile.TemporaryDirectory() as temp:
                path = Path(temp) / "invalid.json"
                path.write_text(content, encoding="utf-8")
                with self.assertRaises(ValueError):
                    load_json(path)


class MigratedEngineeringStateTests(EngineeringStateTests):
    version = "0.2.0"

    def test_new_units_and_ac_operating_point_are_accepted(self):
        point = self.state["requirements"]["operating_points"][0]
        point["output_frequency"] = {"value": 50, "unit": "Hz"}
        point["output_phase_count"] = 3
        point["displacement_angle"] = {"value": 0.45, "unit": "rad"}
        self.assertEqual(validate_state(self.state), [])

    def test_component_stress_reference(self):
        self.state["component_stress"] = [{
            "id": "stress-ref.nominal", "operating_point_ref": "operating-point.nominal",
            "document": {"uri": "component-stress.json", "media_type": "application/json",
                         "size_bytes": 11265, "role": "component-stress"},
            "evidence_refs": ["evidence.design-brief"]}]
        self.assertEqual(validate_state(self.state), [])
        self.state["component_stress"][0]["operating_point_ref"] = "operating-point.missing"
        self.assertInvalid("unknown operating point")


class CompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.state = load_json(ROOT / "examples/dab-10kw/engineering-state.json")

    def test_0_1_state_validates_against_the_frozen_0_1_schemas(self):
        # AIPE-Workflows calls validate_state(state, core_dir / "schemas") with a 0.1.0 state.
        self.assertEqual(validate_state(self.state, ROOT / "schemas"), [])
        self.assertEqual(aipe_core.validate(self.state), [])

    def test_0_2_fields_are_not_accepted_in_a_0_1_state(self):
        self.state["component_stress"] = []
        self.assertTrue(validate_state(self.state))

    def test_frozen_0_1_schemas_are_the_released_ones(self):
        directory = aipe_core.schema_dir("0.1.0")
        names = sorted(path.name for path in directory.glob("*.schema.json"))
        self.assertEqual(len(names), 14)
        for path in directory.glob("*.schema.json"):
            self.assertTrue(load_json(path)["$id"].startswith(aipe_core.schema_base("0.1.0")), path)

    def test_current_schema_ids_follow_the_release(self):
        directory = aipe_core.schema_dir()
        self.assertEqual(len(list(directory.glob("*.schema.json"))), 16)
        for path in directory.glob("*.schema.json"):
            self.assertEqual(load_json(path)["$id"], aipe_core.schema_base() + path.name)
            self.assertNotIn("v0.1.0", path.read_text(encoding="utf-8"))

    def test_migration_is_a_copy_and_idempotent(self):
        migrated = aipe_core.migrate_state(self.state)
        self.assertEqual(self.state["schema_version"], "0.1.0")
        self.assertEqual(migrated["schema_version"], "0.2.0")
        self.assertEqual(aipe_core.migrate_state(migrated), migrated)
        self.assertEqual({k: v for k, v in migrated.items() if k != "schema_version"},
                         {k: v for k, v in self.state.items() if k != "schema_version"})
        with self.assertRaises(ValueError):
            aipe_core.migrate_state({"schema_version": "0.0.1"})
        with self.assertRaises(ValueError):
            aipe_core.migrate_state(migrated, to="0.1.0")

    def test_version_matches_everywhere(self):
        text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn(f'version = "{aipe_core.__version__}"', text)
        # Patch releases do not change the schemas: the package is 0.2.z, the schema release 0.2.0.
        self.assertEqual(aipe_core.CURRENT_VERSION, "0.2.0")
        self.assertEqual(aipe_core.__version__.rsplit(".", 1)[0], aipe_core.CURRENT_VERSION.rsplit(".", 1)[0])
        manifest = load_json(ROOT / "aipe.yaml")
        line = aipe_core.__version__.rsplit(".", 1)[0] + ".x"
        self.assertEqual((manifest["compatibility"]["core"], manifest["compatibility"]["engineering_state"]), (line, line))
        self.assertIn(f"## {aipe_core.__version__} ", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))


class ShippedExampleTests(unittest.TestCase):
    def test_every_example_document_is_available_by_name(self):
        names = aipe_core.example_names()
        self.assertEqual(names, ["dab-10kw/component-stress", "dab-10kw/component-stress-half-load",
                                 "dab-10kw/component-stress-set", "dab-10kw/engineering-state",
                                 "inverter-100kw/component-stress"])
        for name in names:
            with self.subTest(name=name):
                document = aipe_core.load_example(name)
                self.assertEqual(document, load_json(ROOT / "examples" / f"{name}.json"))
                self.assertEqual(aipe_core.validate(document), [])
                document["id"] = "changed.locally"  # a fresh dictionary each time
                self.assertNotEqual(aipe_core.load_example(name)["id"], "changed.locally")

    def test_paths_work_for_sets_and_unknown_names_are_explained(self):
        stress_set = aipe_core.load_stress_set(aipe_core.example_path("dab-10kw/component-stress-set"))
        self.assertEqual(len(stress_set.members), 2)
        with self.assertRaises(KeyError) as caught:
            aipe_core.example_path("dab-10kw/missing")
        self.assertIn("inverter-100kw/component-stress", str(caught.exception))
        with self.assertRaises(KeyError):
            aipe_core.example_path("../pyproject")


class PackagingTests(unittest.TestCase):
    """The README is the PyPI project page and the release workflow is what PyPI trusts."""

    def test_readme_links_are_absolute_and_pinned_to_this_release(self):
        import re
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        targets = re.findall(r"\]\(([^)]+)\)", text)
        self.assertGreater(len(targets), 10)
        base = "https://github.com/AIPE-Labs/AIPE-Core/blob/"
        for target in targets:
            with self.subTest(target=target):
                self.assertTrue(target.startswith("https://"), "relative links do not resolve on PyPI")
                if target.startswith(base):
                    tag, _, path = target[len(base):].partition("/")
                    self.assertEqual(tag, f"v{aipe_core.__version__}")
                    self.assertTrue((ROOT / path).exists(), path)
        self.assertIn(f"AIPE-Core@v{aipe_core.__version__}", text)
        self.assertIn('pip install "aipe-core[validation]"', text)

    def test_release_workflow_matches_the_pypi_trusted_publisher(self):
        # PyPI is configured with: project aipe-core, workflow release.yml, environment pypi.
        workflow = ROOT / ".github/workflows/release.yml"
        text = workflow.read_text(encoding="utf-8")
        self.assertIn('name = "aipe-core"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertIn("      name: pypi\n", text)
        self.assertEqual(text.count("id-token: write"), 1)
        publish = text.split("\n  publish:\n", 1)[1]  # the only job with the PyPI identity runs no repository code
        self.assertIn("id-token: write", publish)
        for word in ("actions/checkout", "run:", "contents:"):
            self.assertNotIn(word, publish)
        self.assertRegex(text, r"uses: actions/upload-artifact@[0-9a-f]{40}\b")
        self.assertRegex(publish, r"uses: actions/download-artifact@[0-9a-f]{40}\b")
        self.assertIn("permissions: {}\n", text)  # nothing at workflow level
        self.assertRegex(text, r"uses: pypa/gh-action-pypi-publish@[0-9a-f]{40}\b")
        for word in ("password", "secrets.", "skip-existing"):
            self.assertNotIn(word, text)


class QuickstartTests(unittest.TestCase):
    """What aipe.yaml tells the Registry about starting this package."""

    def run_cli(self, *arguments):
        import contextlib
        import io

        from aipe_core.cli import main
        with contextlib.redirect_stdout(io.StringIO()) as output:
            code = main(list(arguments))
        return code, output.getvalue()

    def test_manifest_names_this_release_and_real_commands(self):
        manifest = load_json(ROOT / "aipe.yaml")
        quickstart = manifest["quickstart"]
        self.assertEqual(quickstart["install"], f'python -m pip install "aipe-core[validation]=={aipe_core.__version__}"')
        for entry in quickstart["entry_points"]:
            self.assertIn(f"/blob/v{aipe_core.__version__}/", entry["url"])
            self.assertTrue((ROOT / entry["url"].split(f"/blob/v{aipe_core.__version__}/")[1]).exists())
        for key in ("self_test", "first_command"):
            program, *arguments = quickstart[key].split()
            self.assertEqual(program, "aipe-core")
            code, _ = self.run_cli(*arguments)
            self.assertEqual(code, 0, quickstart[key])
        for task in manifest["tasks"]:
            self.assertIn(task["capability"], manifest["capabilities"])
            self.assertNotIn("aipe.core", task.get("next", []))

    def test_self_test_passes_and_says_what_it_shows(self):
        code, text = self.run_cli("self-test", "--strict")
        self.assertEqual(code, 0, text)
        self.assertNotIn("FAIL", text)
        self.assertIn("valid against the shipped schemas", text)
        self.assertIn("does not validate your own", text)

    def test_self_test_fails_on_a_broken_installation(self):
        from unittest import mock

        from aipe_core import selftest
        with mock.patch.object(selftest, "example_names", return_value=["dab-10kw/component-stress"]):
            code, text = self.run_cli("self-test")
        self.assertEqual(code, 1)
        self.assertIn("FAILED", text)

    def test_describe_and_examples(self):
        code, text = self.run_cli("examples")
        self.assertEqual((code, len(text.splitlines())), (0, 5))
        code, text = self.run_cli("describe", "inverter-100kw/component-stress")
        self.assertEqual(code, 0)
        self.assertIn("6 positions", text)
        self.assertIn("113.5 A rms", text)
        for name in ("dab-10kw/component-stress-set", str(ROOT / "examples/dab-10kw/engineering-state.json")):
            self.assertEqual(self.run_cli("describe", name)[0], 0)
        self.assertEqual(self.run_cli("validate", "dab-10kw/component-stress")[0], 0)


class ReleaseNotesTests(unittest.TestCase):
    def test_version_and_changelog_section(self):
        from scripts.release_notes import changelog_section, project_version
        self.assertEqual(project_version((ROOT / "pyproject.toml").read_text(encoding="utf-8")),
                         aipe_core.__version__)
        text = "# Changelog\n\n## 0.3.0 — 2027-01-01\n\nNew.\n\n- item\n\n## 0.2.0 — 2026-12-01\n\nOld.\n\n## 0.1.0\n"
        self.assertEqual(changelog_section(text, "0.3.0"), "New.\n\n- item\n")
        self.assertEqual(changelog_section(text, "0.2.0"), "Old.\n")
        self.assertIsNone(changelog_section(text, "0.1.0"))  # heading without content
        self.assertIsNone(changelog_section(text, "0.2"))
        self.assertIsNone(changelog_section(text, "0.4.0"))
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertTrue(changelog_section(changelog, aipe_core.__version__))
        notes = changelog_section(changelog, "0.2.0")
        self.assertIn("Component Stress", notes)
        self.assertNotIn("First tagged release", notes)
        self.assertNotIn("Patch release", notes)


if __name__ == "__main__":
    unittest.main()
