"""Offline mutations of the manufacturer probe's comparison boundary."""

import json
import unittest
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

from engines.orca.native.verify import MESHES
from qualification.snapmaker import capture, factory, pipeline, prepare

diagnostics = import_module("engines.snapmaker-orca.factory.diagnostics")


class PrintControls(unittest.TestCase):
    def test_scheduler_notice_cannot_replace_or_hide_processor_diagnostics(self):
        result = 'original processor warnings: [{"code":"1000C001"}]\n'
        expected = "control\n" + result
        notice = diagnostics.TBB_LIMIT
        observed = "control\n" + notice + result
        diagnostics.compare(expected, observed, 4)
        diagnostics.compare(expected, expected, 4)
        diagnostics.compare(expected, expected, 8)
        for cpus, changed in (
            (8, observed),
            (4, observed.replace("5 workers", "6 workers")),
            (4, observed.replace("1000C001", "other")),
            (4, observed.replace(result, "")),
            (4, observed.replace(notice, notice * 2)),
            (4, notice + expected),
            (4, observed + "unknown\n"),
        ):
            with (
                self.subTest(cpus=cpus, changed=changed),
                self.assertRaises(ValueError),
            ):
                diagnostics.compare(expected, changed, cpus)

    def test_translation_uses_the_second_fixture_and_system_presets(self):
        self.assertEqual(capture.digest(prepare.box(30)), MESHES["moved"])
        args = capture.command(Path("/tmp/moved"), "moved")
        self.assertEqual(args[2], "/tmp/moved/machine.json;/tmp/moved/process.json")
        self.assertEqual(args[4], "/tmp/moved/filament.json")
        self.assertEqual(args[-3:], ["--slice", "0", "/in/moved.stl"])
        with self.assertRaises(ValueError):
            capture.run("moved")

    def test_only_the_tower_changes_and_the_warning_is_required(self):
        source = {"enable_prime_tower": "1", "temperature_vitrification": ["45"]}
        applied = source | {"enable_prime_tower": "0"}
        release = {"layerZ": ["0.25"]}
        stage = {
            "layers": [{"areaNm2": 80_000_000_000_000, "zNm": 250_000}],
            "moves": 818,
            "timelapseCode": 0,
            "warnings": [pipeline.BED_WARNING],
        }
        pipeline.check_stages(stage, applied, source, release)
        for change in (
            {"layers": []},
            {"layers": [{"areaNm2": 80_000_000_000_000, "zNm": 250_001}]},
            {"layers": [{"areaNm2": 79_999_999_999_999, "zNm": 250_000}]},
            {"warnings": []},
            {"warnings": [pipeline.BED_WARNING | {"params": ["1"]}]},
            {"warnings": [pipeline.BED_WARNING, pipeline.BED_WARNING]},
            {"timelapseCode": 1},
            {"moves": 0},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                pipeline.check_stages(stage | change, applied, source, release)
        for config in (source, applied | {"temperature_vitrification": ["65"]}):
            with self.assertRaises(ValueError):
                pipeline.check_stages(stage, config, source, release)

    def test_effective_differences_preserve_repeated_entries(self):
        def fields(lines):
            return pipeline.settings(
                b"; CONFIG_BLOCK_START\n; wipe_tower_x = 15.000\n; wipe_tower_x = 15\n"
                + lines
                + b"; CONFIG_BLOCK_END\n"
            )

        source = fields(
            b"; filament_multi_colors = #F2754E\n; nozzle_volume_type = standard\n"
            b"; overhang_totally_speed = 10,10\n"
        )
        cli = fields(
            b"; compatible_machine_expression_group = ;;\n; compatible_printers_condition = \n"
            b'; compatible_process_expression_group = ""\n; different_settings_to_system = ;;\n'
            b'; filament_multi_colors = ""\n; inherits_group = ;;\n'
            b"; nozzle_volume_type = standard,standard,standard,standard\n"
            b"; overhang_totally_speed = 10\n"
        )
        pipeline.check_settings(source, cli)
        for row in ("; wipe_tower_x = 15.000", "; compatible_printers_condition = "):
            changed = cli.copy()
            del changed[row]
            with self.assertRaises(ValueError):
                pipeline.check_settings(source, changed)

    def test_matching_estimates_cannot_mask_changed_commands(self):
        cli = {"bytes": 70692, "estimates": {"layers": 15}, "executableSha256": "cli"}
        source = cli | {
            "bytes": 70494,
            "normalizedSha256": pipeline.SOURCE_SHA["original"],
            "effectiveSha256": "919c8fbb85a9efcc58240cbb07e27719fc994aa30d6b6ae5fafa03014ac4ab41",
        }
        pipeline.check_output("original", source, cli)
        for key in ("executableSha256", "effectiveSha256", "normalizedSha256"):
            with self.assertRaisesRegex(ValueError, key):
                pipeline.check_output("original", source | {key: "changed"}, cli)
        with self.assertRaisesRegex(ValueError, "normalizedSha256"):
            pipeline.check_output("moved", source, cli)

    def test_moved_cli_requires_identical_export_and_diagnostics(self):
        control = {
            "diagnostics": ["missing colors", factory.EXCLUSION],
            "sliceDynamicRequests": [],
            "plateWarning": "",
        }
        log = {"log": control["diagnostics"], "dynamicRequests": []}
        plate = {"warning_message": ""}
        data = json.dumps({"temperature_vitrification": ["45"]}).encode()
        with (
            patch.object(capture, "run", return_value=(data, log)),
            patch.object(capture, "completed_plate", return_value=plate),
            patch.object(Path, "read_bytes", return_value=data) as read,
            patch.object(
                capture, "output", return_value={"normalizedSha256": pipeline.MOVED_SHA}
            ),
        ):
            pipeline.moved_plate({}, control)
            plate["warning_message"] = "unexpected"
            with self.assertRaisesRegex(ValueError, "diagnostics"):
                pipeline.moved_plate({}, control)
            plate["warning_message"] = ""
            log["log"] = ["missing colors"]
            with self.assertRaisesRegex(ValueError, "diagnostics"):
                pipeline.moved_plate({}, control)
            read.return_value = b"{}"
            with self.assertRaisesRegex(ValueError, "settings"):
                pipeline.moved_plate({}, control)
