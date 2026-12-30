"""Offline negative controls for Snapmaker's source/release comparison."""

import json
import unittest
from pathlib import Path
from unittest.mock import patch

from qualification.snapmaker import capture, factory


class FactoryControls(unittest.TestCase):
    def test_missing_presets_cannot_fall_back_to_flattening(self):
        for mode in ("factory", "triangle", "unknown"):
            with self.assertRaises(ValueError):
                capture.run(mode)
        with self.assertRaises(ValueError):
            capture.run("slice", {})

    def test_only_unmodified_bed_is_sliced(self):
        for mode in ("triangle", "factory"):
            out = Path("/tmp") / mode
            args = capture.command(out, mode)
            self.assertEqual(args[2], f"{out}/machine.json;{out}/process.json")
            self.assertEqual(args[4], f"{out}/filament.json")
            self.assertEqual("--slice" in args, mode == "factory")
            self.assertEqual(args[-1], "/in/original.stl")

    def test_only_restore_native_collection_metadata_and_filament_id(self):
        bundle = {
            "source": '{"filament_ids":["abc"]}',
            "machine": '{"name":"test"}',
            "process": "{}",
            "filament": "{}",
        }
        expected = {
            "machine": {"name": "test", "type": "machine"},
            "process": {"type": "process"},
            "filament": {"type": "filament", "filament_id": "abc"},
        }
        pins = {
            k: capture.digest(json.dumps(v, sort_keys=True).encode())
            for k, v in expected.items()
        }
        pins["source"] = capture.digest(bundle["source"].encode())
        _, files = factory.prepare(bundle, pins)
        self.assertEqual({k: json.loads(v) for k, v in files.items()}, expected)
        for key in bundle:
            with self.subTest(key=key), self.assertRaises(ValueError):
                factory.prepare(bundle | {key: '{"unexpected":"option"}'}, pins)

    def test_drift_preserves_all_values_and_repeats_only_singletons(self):
        leaves = {"gcode_flavor": "marlin"} | {str(i): ["0"] for i in range(54)}
        flat = {"gcode_flavor": "klipper", "compatible_printers_condition": ""}
        flat.update({str(i): ["1"] for i in range(54)})
        release = flat | {str(i): ["1", "1"] for i in range(15)}
        source = release.copy()
        del source["compatible_printers_condition"]
        factory.check_drift(leaves, flat, source, release)
        for delta in (
            {"gcode_flavor": "marlin"},
            {"0": ["1", "0"]},
            {"0": ["1"]},
            {"15": ["1", "1"]},
        ):
            with self.assertRaises(ValueError):
                factory.check_drift(leaves, flat, source | delta, release | delta)
        with self.assertRaises(ValueError):
            factory.check_drift(leaves, flat, source, release | {"53": ["0"]})
        with self.assertRaises(ValueError):
            factory.check_drift(leaves | {"53": ["1"]}, flat, source, release)

    def test_full_config_checks_presence_values_and_order(self):
        source = {
            "filament_multi_colors": ["#F2754E"],
            "nozzle_volume_type": ["standard"],
            "overhang_totally_speed": ["10", "10"],
            "process_flow_support": ["standard", "high_flow"],
        }
        release = source | {
            "filament_multi_colors": [""],
            "nozzle_volume_type": ["standard"] * 4,
            "overhang_totally_speed": ["10"],
            "compatible_machine_expression_group": [""] * 3,
            "compatible_printers_condition": "",
            "compatible_process_expression_group": [""],
            "different_settings_to_system": [""] * 3,
            "inherits_group": [""] * 3,
        }
        factory.compare(source, release)
        for delta in (
            {"filament_multi_colors": ["#FFFFFF"]},
            {"nozzle_volume_type": ["standard"] * 3},
            {"overhang_totally_speed": ["10", "10"]},
            {"inherits_group": ["", "parent", ""]},
            {"process_flow_support": ["high_flow", "standard"]},
            {"unexpected": ""},
        ):
            with self.assertRaises(ValueError):
                factory.compare(source, release | delta)
        with self.assertRaises(ValueError):
            factory.compare(source | {"compatible_printers_condition": ""}, release)

    def test_identical_estimates_cannot_excuse_changed_commands(self):
        log = {"log": [factory.EXCLUSION], "dynamicRequests": []}
        control = {
            "plateWarning": "",
            "diagnostics": log["log"],
            "sliceDynamicRequests": [],
            "gcode": {"executableSha256": "original", "estimates": {"layers": 15}},
        }
        pins = {"gcode": {"bytes": 42, "normalizedSha256": "a", "effectiveSha256": "b"}}
        output = control["gcode"] | pins["gcode"]
        with (
            patch.object(
                capture, "completed_plate", return_value={"warning_message": ""}
            ),
            patch.object(Path, "read_bytes", return_value=b""),
            patch.object(capture, "output", return_value=output),
        ):
            factory.check_plate(log, control, pins)
            output["executableSha256"] = "different"
            with self.assertRaisesRegex(ValueError, "G-code"):
                factory.check_plate(log, control, pins)
            pins["gcode"]["executableSha256"] = "different"
            with self.assertRaisesRegex(ValueError, "pin set"):
                factory.check_plate(log, control, pins)

    def test_exclusion_control_changes_one_field_and_removes_one_error(self):
        control = {
            "diagnostics": ["missing colors", factory.EXCLUSION],
            "exportDynamicRequests": [],
        }
        original = {"bed_exclude_area": ["0x0"], "gcode_flavor": "klipper"}
        triangle = original | {"bed_exclude_area": factory.TRIANGLE}
        log = {"log": ["missing colors"], "dynamicRequests": []}
        factory.check_triangle(original, triangle, log, control)
        for variant, trace in (
            (original, log),
            (triangle | {"gcode_flavor": "marlin"}, log),
            (triangle, log | {"log": []}),
            (triangle, log | {"log": control["diagnostics"]}),
            (triangle, log | {"dynamicRequests": ["unexpected"]}),
        ):
            with self.assertRaises(ValueError):
                factory.check_triangle(original, variant, trace, control)
