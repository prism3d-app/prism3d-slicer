import hashlib
import io
import os
import struct
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from engines.prusaslicer.config.replay import LIMIT, compare
from engines.prusaslicer.profiles import STOCK


def words(*values):
    return struct.pack(f"<{len(values)}I", *values)


def text(value):
    data = value.encode()
    return words(len(data)) + data


def settings(selection, binary):
    model, printer, process, filament = selection
    return {
        "printer_model": words(3, 0, 0) + text(model),
        "printer_settings_id": words(3, 0, 0) + text(printer),
        "print_settings_id": words(3, 0, 0) + text(process),
        "filament_settings_id": words(0x4003, 0, 1, 0) + text(filament),
        "nozzle_diameter": words(0x4001, 0, 1, 0) + struct.pack("<d", 0.4),
        "post_process": words(0x4003, 0, 0),
        "binary_gcode": words(8, 0, 0, binary),
        "start_gcode": words(3, 0, 0) + text("PRIVATE\n::error::\0"),
        "overrides": words(0x4005, 1, 2, 1, 0) + struct.pack("<dI", 1.25, 1),
    }


def encode(options):
    return words(len(options)) + b"".join(text(k) + options[k] for k in sorted(options))


def stream(change=None):
    data = text("prusa-config-v1") + words(6)
    for row in STOCK:
        for binary in (0, 1):
            options = settings(row, binary)
            if change and row == STOCK[0] and binary:
                change(options)
            data += b"".join(map(text, row)) + words(binary) + encode(options)
    return data


class PrusaConfig(unittest.TestCase):
    def setUp(self):
        self.report = io.StringIO()
        self.enterContext(redirect_stdout(self.report))

    def tearDown(self):
        self.assertNotIn("PRIVATE", self.report.getvalue())

    def test_all_six_settings_digests_exclude_the_request_header(self):
        compare(stream(), stream())
        report = self.report.getvalue()
        for row in STOCK:
            for binary, mode in enumerate(("gcode", "bgcode")):
                data = encode(settings(row, binary))
                self.assertIn(f"{row[0]} {mode} keys=9 bytes={len(data)} "
                              f"settingsSha256={hashlib.sha256(data).hexdigest()}", report)
        self.assertEqual(report.count("differences=1 keys=binary_gcode"), 3)

    def test_reject_drift_even_in_an_opaque_template(self):
        with self.assertRaisesRegex(ValueError, "runs differ"):
            compare(stream(), stream().replace(b"PRIVATE", b"CHANGED"))

    def test_refuse_unexpected_format_changes_including_added_and_removed_keys(self):
        def change(options):
            del options["start_gcode"]
            options["extra"] = words(2, 0, 0, 0)
            options["overrides"] = options["overrides"][:-4] + words(0)

        changed = stream(change)
        with self.assertRaisesRegex(ValueError, "unreviewed format"):
            compare(changed, changed)
        self.assertIn("keys=binary_gcode,extra,overrides,start_gcode", self.report.getvalue())

    def test_refuse_bad_framing_or_wrong_selection(self):
        data = stream()
        for invalid in (data[:20], data[:-1], data + b"x", bytes(LIMIT + 1),
                        data.replace(words(6), words(5), 1),
                        data.replace(b"MK4S", b"FAKE", 1),
                        data.replace(text("overrides"), text("post_process"), 1)):
            with self.assertRaises(ValueError):
                compare(invalid, invalid)

    def test_refuse_mismatched_identity_and_malformed_values_even_if_repeatable(self):
        for key, value in (
            ("filament_settings_id", words(0x4003, 0, 1, 0) + text("Prusament PLA @HF0.4")),
            ("printer_settings_id", words(3, 0, 0) + text(STOCK[1][1])),
            ("binary_gcode", words(8, 0, 0, 0)),
            ("post_process", words(0x4003, 0, 1, 0) + text("PRIVATE")),
            ("overrides", words(0x4007, 0, 0)),
            ("overrides", words(0x4005, 0, 1, 1)),
            ("overrides", words(5, 0, 0) + struct.pack("<dI", 1.0, 2)),
            ("overrides", words(1, 0, 0) + struct.pack("<d", float("nan"))),
        ):
            data = stream(lambda options: options.update({key: value}))
            with self.assertRaises(ValueError):
                compare(data, data)

    def test_runtime_and_observer_must_verify_before_timeout_wrapper(self):
        script = Path(__file__).resolve().parents[3] / "engines/prusaslicer/config/run.sh"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            def pin(name, lock):
                digest = hashlib.sha256((root / name).read_bytes()).hexdigest()
                (root / lock).write_text(f"{digest}  {name}\n")

            def attempt():
                result = subprocess.run(
                    ["sh", script], cwd=root, capture_output=True, timeout=5,
                    env={"PATH": f"{directory}:{os.environ['PATH']}"},
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, b"")
                self.assertNotIn(b"PRIVATE", result.stderr)
                return (root / "attempted").exists()

            wrapper = root / "timeout"
            wrapper.write_text("#!/bin/sh\ntouch attempted\necho PRIVATE\necho PRIVATE >&2\nexit 124\n")
            wrapper.chmod(0o700)
            (root / "config-reference").write_bytes(b"observer")
            (root / "runtime").write_bytes(b"runtime")
            pin("config-reference", "config-reference.sha256")
            pin("runtime", "build.sha256")
            pin("build.sha256", "candidate.sha256")
            for name in ("runtime", "build.sha256", "config-reference"):
                path = root / name
                original = path.read_bytes()
                path.write_bytes(b"drift")
                self.assertFalse(attempt())
                path.write_bytes(original)
            self.assertTrue(attempt())
