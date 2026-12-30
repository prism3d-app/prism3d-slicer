"""Offline controls for the opt-in manufacturer CLI experiment."""

import unittest
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path

from engines.orca.native.verify import MESHES
from qualification.snapmaker import capture, diagnostics, prepare


class ReleaseControls(unittest.TestCase):
    def test_only_the_exact_four_cpu_slice_suffix_is_separate(self):
        base = ["[warning] missing colors", "[error] exclusion"]
        suffix = ["", diagnostics.TBB_LIMIT.rstrip("\n")]
        lines = base + suffix
        for mode in ("slice", "factory", "moved"):
            with redirect_stderr(StringIO()) as log:
                self.assertEqual(diagnostics.release_log(mode, lines, 4), base)
            self.assertIn(suffix[-1], log.getvalue())
        for mode, cpus, changed in (
            ("slice", 8, lines),
            ("flat", 4, lines),
            ("slice", 4, lines + suffix),
            ("slice", 4, suffix + base),
            ("slice", 4, lines + ["unexpected"]),
            ("slice", 4, base + [suffix[-1]]),
            ("slice", 4, base + ["", suffix[-1].replace("5 workers", "6 workers")]),
            ("slice", 4, base[:-1] + suffix),
        ):
            with (
                self.subTest(mode=mode, cpus=cpus, changed=changed),
                redirect_stderr(StringIO()),
            ):
                self.assertNotEqual(diagnostics.release_log(mode, changed, cpus), base)

    def test_release_control_failures_identify_the_channel(self):
        log = {"log": ["control"], "dynamicRequests": []}
        sliced = log | {"dynamicRequests": ["additional.so"]}
        capture.check_controls(b"x", b"x", log, log, sliced)
        with self.assertRaisesRegex(ValueError, "settings export drift") as result:
            capture.check_controls(b"private settings", b"x", log, log, sliced)
        self.assertNotIn("private settings", str(result.exception))
        with self.assertRaisesRegex(ValueError, "additional.so"):
            capture.check_controls(b"x", b"x", sliced, log, log)
        changed = sliced | {"log": ["extra notice", "x" * 4096]}
        with self.assertRaisesRegex(ValueError, "extra notice") as result:
            capture.check_controls(b"x", b"x", log, log, changed)
        self.assertLess(len(str(result.exception)), 2100)

    def test_same_plate_without_stock_execution(self):
        mesh = prepare.box()
        self.assertEqual(len(mesh), 684)
        self.assertEqual(capture.digest(mesh), MESHES["original"])

    def test_slice_uses_explicit_inputs_and_bed(self):
        out = Path("/tmp/slice")
        args = capture.command(out, "slice")
        self.assertEqual(args[0], "/app/bin/snapmaker-orca")
        self.assertEqual(args[-3:], ["--slice", "0", "/in/original.stl"])
        self.assertEqual(args[args.index("--curr-bed-type") + 1], "Textured PEI Plate")
        self.assertEqual(capture.command(out, "flat"), args[:-3] + args[-1:])

    def test_library_probe_is_not_a_loaded_dependency(self):
        inventory = "abc  /lib/core.so\ndef  /lib/loader.so\n"
        trace = (
            "1: calling init: /lib/loader.so\n"
            "1: calling init: /lib/core.so\n"
            "1: file=optional.so [0];  dynamically loaded by /app/bin/snapmaker-orca [0]\n"
        )
        self.assertEqual(capture.check_loader(trace, inventory), ["optional.so"])
        for changed in (
            trace + "1: calling init: /lib/optional.so\n",
            trace.replace("/lib/core.so", "/tmp/core.so"),
            trace.replace("calling init: /lib/core.so", ""),
        ):
            with self.assertRaisesRegex(ValueError, "closure"):
                capture.check_loader(changed, inventory)

    def test_export_checks_native_template_decoding_and_inherited_fields(self):
        selection = {
            "fields": {"gcode_flavor": "klipper"},
            "templateSha256": {
                "machine_end_gcode": capture.digest(rb"END \"x\"\n"),
                "filament_start_gcode": capture.digest(b""),
            },
        }
        export = {
            "gcode_flavor": "klipper",
            "machine_end_gcode": 'END "x"\n',
            "filament_start_gcode": [""],
        }
        capture.check_export(export, selection)
        for key, value in (
            ("gcode_flavor", "marlin"),
            ("machine_end_gcode", r"END \"x\"\n"),
            ("machine_end_gcode", 'END "x"'),
            ("filament_start_gcode", ["\n"]),
        ):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                capture.check_export(export | {key: value}, selection)

    def test_count_layer_travel_deposition_and_retraction_separately(self):
        body = (
            "G1 X0 Y0 E1\n;LAYER_CHANGE\nG1 F200\nG1 X1 Y2\nG1 Z.2\n"
            "G1 E1\nG1 X3 Y4 E.5 ; deposit\n;WIPE_START\nG1 X8 Y9 E-.5\n"
            "G3 Z.6 I.2 J.3 P1\n"
        )
        self.assertEqual(
            capture.motion(body),
            {
                "layerG1": 6,
                "travelG1": 2,
                "xyDeposits": 1,
                "depositBounds": {"X": [3, 3], "Y": [4, 4]},
                "wipes": 1,
                "arcs": 1,
            },
        )
        with self.assertRaisesRegex(ValueError, "XY deposition"):
            capture.motion(body.replace("X3 Y4", "X3"))

    def test_vendor_header_required_exactly_once(self):
        header = b"; generated by Snapmaker Orca 2.4.3 on 2026-01-01 at 12:34:56\n"
        for data in (header * 2, header.replace(b"Snapmaker Orca", b"OrcaSlicer")):
            with self.assertRaisesRegex(ValueError, "generator"):
                capture.output(data)
