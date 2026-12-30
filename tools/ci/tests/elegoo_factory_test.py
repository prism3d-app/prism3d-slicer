"""Synthetic refusal tests for the ELEGOO source/release comparison."""

import io
import json
import sys
import unittest
from contextlib import redirect_stderr
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

check = import_module("engines.elegoo-slicer.factory.check")
resolution = import_module("engines.elegoo-slicer.factory.resolution")
fixtures = import_module("engines.elegoo-slicer.fixtures")
with patch.dict(sys.modules, fixtures=fixtures):
    capture = import_module("engines.elegoo-slicer.capture")


def settings(count):
    shared = {
        "extruder_clearance_radius": "68",
        "machine_start_gcode": "G90\n",
        "flush_volumes_matrix": ["0", "900", "187", "0"] if count == 2 else ["0"],
    }
    source = {
        **shared,
        "filament_map": ["1"] * count,
        "filament_multi_colour": [""],
        "filament_colour_type": ["1"],
    }
    release = {
        **shared,
        "filament_map": ["1"],
        "compatible_machine_expression_group": [""] * (count + 2),
        "compatible_process_expression_group": [""] * count,
        "compatible_printers_condition": "",
        "different_settings_to_system": [""] * (count + 2),
        "inherits_group": [""] * (count + 2),
    }
    return source, release


class PlateResolution(unittest.TestCase):
    def test_missing_or_nonempty_condition_is_not_a_default(self):
        for field in ("compatible_printers_condition", "compatible_prints_condition"):
            preset = {
                "compatible_printers_condition": "",
                "compatible_prints_condition": "",
            }
            for value in ("printer_model == X", " ", None, [], False):
                with (
                    self.subTest(field=field, value=value),
                    self.assertRaises(ValueError),
                ):
                    resolution.omit_empty_conditions(
                        "filament", {**preset, field: value}
                    )
            del preset[field]
            with self.assertRaises(ValueError):
                resolution.omit_empty_conditions("filament", preset)

    def test_only_two_cli_slot_vectors_remain_in_the_last_project_export(self):
        for count, requested in ((1, ["2"]), (2, ["1", "2"])):
            source, release = settings(count)
            project = resolution.expected_export("project", source, release)
            self.assertEqual(
                capture.changed(source, project), release.keys() - source.keys()
            )
            control = resolution.expected_export("omit-empty", source, release)
            self.assertEqual(
                control,
                {
                    **source,
                    "inherits_group": [""] * (count + 2),
                    "different_settings_to_system": [""] * (count + 2),
                },
            )
            self.assertEqual(
                resolution.expected_export("nozzle-2", source, release),
                {**release, "filament_map": requested},
            )

    def test_nozzle_two_is_exported_but_must_not_reach_the_plate(self):
        source, _ = settings(2)
        prefix = b"T1\nM6211 T0\n; CONFIG_BLOCK_START\n"
        conditions = (
            b"; compatible_machine_expression_group = ;;;\n"
            b"; compatible_printers_condition = \n"
            b"; compatible_process_expression_group = ;\n"
        )
        slots = b"; different_settings_to_system = ;;;\n"
        cooling = b"; filament_cooling_before_tower = 10,10\n; filament_map = 1,1\n"
        end = b"; filament_multitool_ramming = 0,0\n; inherits_group = ;;;\n; CONFIG_BLOCK_END\n"
        baseline = prefix + conditions + slots + cooling + end
        project = (
            slots
            + b"; filament_colour_type = 1\n"
            + cooling
            + b'; filament_multi_colour = ""\n'
            + end
        )
        self.assertEqual(
            resolution.expected_gcode("nozzle-2", baseline, source), baseline
        )
        self.assertEqual(
            resolution.expected_gcode("project", baseline, source),
            prefix + conditions + project,
        )
        self.assertEqual(
            resolution.expected_gcode("omit-empty", baseline, source), prefix + project
        )
        for bad in (b"1", b"1,2", b"2,1", b"1,1\n; filament_map = 1,1"):
            with self.assertRaises(ValueError):
                resolution.expected_gcode(
                    "nozzle-2", baseline.replace(b"1,1\n", bad + b"\n"), source
                )
        with self.assertRaises(ValueError):
            resolution.expected_gcode(
                "omit-empty", baseline.replace(b";;;", b";;"), source
            )


class FactoryComparison(unittest.TestCase):
    def test_only_exact_observed_pre_plate_deltas(self):
        for target, count in (("ECC", 1), ("ECC2", 2)):
            source, release = settings(count)
            check.compare(target, source, release)
            for change in (
                {"filament_map": ["1", "1"]},
                {"inherits_group": [""]},
                {"compatible_printers_condition": "other"},
                {"extruder_clearance_radius": "65"},
                {"machine_start_gcode": "G90"},
                {"flush_volumes_matrix": ["0", "187", "900", "0"]},
                {"unknown": ""},
            ):
                with self.subTest(change=change), self.assertRaises(ValueError):
                    check.compare(target, source, {**release, **change})
            del source["filament_multi_colour"]
            with self.assertRaises(ValueError):
                check.compare(target, source, release)

    def test_not_enough_to_match_key_counts_or_collapse_vectors(self):
        flat = {str(i): ["a"] for i in range(59)}
        cli = {key: ["a", "a"] for key in flat}
        cli.update({f"added{i}": "0" for i in range(24)})
        flat["extruder_clearance_radius"] = "65"
        cli["extruder_clearance_radius"] = "68"
        check.check_control("ECC2", flat, cli)
        for bad in (["a", "b"], ["a"], "aa"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                check.check_control("ECC2", flat, {**cli, "0": bad})
        with self.assertRaises(ValueError):
            check.check_control(
                "ECC2", flat, {**cli, "extruder_clearance_radius": "65"}
            )

    def test_inherited_id_and_preset_bytes_are_bound_before_cli_use(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        raw = '{"filament_ids":["inherited"]}'
        bundle = {"ECC_textured": raw}
        pins = {"textured": {"source": fixtures.digest(raw.encode())}}
        for kind in ("filament", "machine", "process"):
            preset = {}
            if kind != "machine":
                preset["compatible_printers_condition"] = ""
            if kind == "filament":
                preset["compatible_prints_condition"] = ""
            bundle[f"ECC_{kind}"] = json.dumps(preset)
            preset["type"] = kind
            if kind == "filament":
                preset["filament_id"] = "inherited"
            pins[kind] = fixtures.digest(json.dumps(preset, sort_keys=True).encode())
        check.prepare("ECC", bundle, pins, root / "ok")
        data = json.loads((root / "ok/filament.json").read_bytes())
        self.assertEqual(data["filament_id"], "inherited")
        self.assertEqual(
            json.loads((root / "ok/filament-omit-empty.json").read_bytes()),
            {"type": "filament", "filament_id": "inherited"},
        )
        for key in ("ECC_textured", "ECC_machine", "ECC_process", "ECC_filament"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                check.prepare("ECC", {**bundle, key: '{"x":"y"}'}, pins, root / key)

    def test_diagnostics_must_be_exact_and_visible(self):
        warning = (
            "SupportSpotsGenerator does not currently handle different materials "
            "properly, only first will be used"
        )
        capture.check_warnings("ECC", [])
        with redirect_stderr(io.StringIO()) as stream:
            capture.check_warnings("ECC2", [warning, warning])
        self.assertIn("NO-GO", stream.getvalue())
        for messages in ([], [warning], [warning, "other"], [warning] * 3):
            with self.subTest(messages=messages), self.assertRaises(ValueError):
                capture.check_warnings("ECC2", messages)
        with self.assertRaises(ValueError):
            capture.check_warnings("ECC", [warning])

    def test_warning_counts_are_specific_to_the_control(self):
        record = Path(fixtures.__file__).parent / "ECC2.json"
        warning = json.loads(record.read_bytes())["warnings"][0]
        counts = {"factory": 2, "rib": 2, "one-box": 1, "no-slowdown": 0}
        for mode, count in counts.items():
            with self.subTest(mode=mode), redirect_stderr(io.StringIO()):
                capture.check_warnings("ECC2", [warning] * count, mode)
                for n in {0, 1, 2, 3} - {count}:
                    with self.assertRaises(ValueError):
                        capture.check_warnings("ECC2", [warning] * n, mode)
                with self.assertRaises(ValueError):
                    capture.check_warnings("ECC2", ["other"], mode)

    def test_warning_controls_keep_both_factory_filaments_and_colours(self):
        out = Path("/tmp/out")
        args = capture.command("ECC2", "cool", "factory", out)
        pair = args.copy()
        pair[2] = "/tmp/presets/machine.json;/tmp/presets/no-slowdown.json"
        self.assertEqual(capture.command("ECC2", "cool", "no-slowdown", out), pair)
        single = args[:-1]
        single[single.index("--load-filament-ids") + 1] = "1"
        self.assertEqual(capture.command("ECC2", "cool", "one-box", out), single)
        for mode in ("one-box", "no-slowdown"):
            with self.assertRaises(ValueError):
                capture.command("ECC", "cool", mode, out)

    def test_slowdown_control_changes_one_setting_and_one_metadata_line(self):
        enabled = b'"enable_overhang_speed": "1"'
        off = b'"enable_overhang_speed": "0"'
        rest = b', "enable_support": "0"}'
        self.assertEqual(
            check.disable_slowdown(b"{" + enabled + rest), b"{" + off + rest
        )
        for bad in (off, rest, enabled + enabled):
            with self.assertRaises(ValueError):
                check.disable_slowdown(bad)
        header = b"G1 X1\n; CONFIG_BLOCK_START\n"
        setting = b"; enable_overhang_speed = 1\n"
        tail = b"; filament_type = PLA;PLA\n; CONFIG_BLOCK_END\n"
        baseline = header + setting + tail
        control = header + b"; enable_overhang_speed = 0\n" + tail
        check.check_slowdown_delta(baseline, control)
        for bad in (
            baseline,
            control.replace(b"X1", b"X2"),
            control.replace(b";PLA", b""),
        ):
            with self.assertRaises(ValueError):
                check.check_slowdown_delta(baseline, bad)
        for bad in (setting + header + tail, header + setting * 2 + tail):
            with self.assertRaises(ValueError):
                check.check_slowdown_delta(bad, control)

    def test_factory_command_uses_only_the_resolved_inputs_and_fixed_boxes(self):
        args = capture.command("ECC2", "cool", "factory", Path("/tmp/out"))
        self.assertEqual(args[2], "/tmp/presets/machine.json;/tmp/presets/process.json")
        self.assertEqual(
            args[4], "/tmp/presets/filament.json;/tmp/presets/filament.json"
        )
        self.assertEqual(args[-2:], ["/in/ECC2/black.stl", "/in/ECC2/white.stl"])
        self.assertIn("Cool Plate", args)
        self.assertIn("--slice", args)

    def test_nozzle_request_never_changes_object_or_filament_assignments(self):
        out = Path("/tmp/out")
        for target, valid, impossible in (("ECC", "1", "2"), ("ECC2", "1,1", "1,2")):
            factory = capture.command(target, "cool", "factory", out)
            i = factory.index("--filament-colour")
            requested = factory.copy()
            requested[i:i] = ["--filament-map", impossible]
            self.assertEqual(
                capture.command(target, "cool", "nozzle-2", out), requested
            )
            project = factory.copy()
            project[i:i] = [
                "--filament-map",
                valid,
                "--filament-colour-type",
                "1",
                "--filament-multi-colour",
                '""',
            ]
            self.assertEqual(capture.command(target, "cool", "project", out), project)
            for index in (2, 4):
                project[index] = project[index].replace(
                    "process.json", "process-omit-empty.json"
                )
                project[index] = project[index].replace(
                    "filament.json", "filament-omit-empty.json"
                )
            self.assertEqual(
                capture.command(target, "cool", "omit-empty", out), project
            )

    def test_rib_changes_only_the_first_mesh(self):
        for target, x in (("ECC", 124), ("ECC2", 116)):
            self.assertEqual(fixtures.rib(target), fixtures.box(x, 1.25))
            self.assertNotEqual(fixtures.rib(target), fixtures.box(x))
            out = Path("/tmp/out")
            expected = capture.command(target, "cool", "factory", out)
            expected[expected.index(f"/in/{target}/black.stl")] = f"/in/{target}.stl"
            self.assertEqual(capture.command(target, "cool", "rib", out), expected)
        with (
            patch.object(fixtures, "box", return_value=b"changed"),
            self.assertRaisesRegex(ValueError, "changed rib mesh"),
        ):
            fixtures.rib("ECC2")
