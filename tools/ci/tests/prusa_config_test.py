import hashlib
import io
import os
import struct
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from engines.prusaslicer.config import snapshot
from engines.prusaslicer.config.replay import LIMIT, compare
from engines.prusaslicer.profiles import STOCK, audit


def words(*values):
    return struct.pack(f"<{len(values)}I", *values)


def text(value):
    data = value.encode()
    return words(len(data)) + data


def settings(selection, binary, *, keys=9):
    model, printer, process, filament = selection
    options = {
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
    if keys == 374:
        options.update({
            "end_gcode": words(3, 0, 0) + text(""),
            "start_filament_gcode": words(0x4003, 0, 1, 0) + text(""),
            "end_filament_gcode": words(0x4003, 0, 1, 0) + text(model + "opaque;\n{1+2}"),
            "before_layer_gcode": words(3, 0, 0) + text("µ\r\n"),
            "layer_gcode": words(3, 0, 0, 3) + b"\xff\0 ",
        })
    for i in range(keys - len(options)):
        options[f"synthetic_{i}"] = words(2, 0, 0, i)
    return options


def encode(options):
    return words(len(options)) + b"".join(text(k) + options[k] for k in sorted(options))


def stream(change=None, *, keys=9):
    data = text("prusa-config-v1") + words(6)
    for row in STOCK:
        for binary in (0, 1):
            options = settings(row, binary, keys=keys)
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


def synthetic_catalog():
    bundle = {"vendor": {"config_version": "2.4.14"}}
    for model, printer, process, filament in STOCK:
        bundle["printer:" + printer] = {
            "printer_model": model,
            "default_print_profile": process,
            "default_filament_profile": "Prusament PLA @HF0.4" if model == "MK4S" else filament,
            "nozzle_diameter": "0.4",
            "binary_gcode": "1",
        }
        bundle["print:" + process] = {"layer_height": "0.2", "inherits": "base"}
        bundle["print:base"] = {"setting": "synthetic"}
        bundle["filament:" + filament] = {
            "temperature": "220" if model == "MINIIS" else "230", "bed_temperature": "60"
        }
    return bundle


class PrusaSnapshot(unittest.TestCase):
    def setUp(self):
        self.report = io.StringIO()
        self.enterContext(redirect_stdout(self.report))
        self.enterContext(redirect_stderr(self.report))
        self.bundle = synthetic_catalog()
        data = stream(keys=374)
        self.results = compare(data, data)
        self.pin_synthetic_records()
        rows = self.expected_inventory()
        digest = hashlib.sha256(("\n".join(rows) + "\n").encode()).hexdigest()
        self.enterContext(patch.object(snapshot, "TEMPLATE_SHA256", digest))

    def pin_synthetic_records(self):
        # Independent test-only references. Never regenerate the real measurements.
        rows = {}
        for row, pair in self.results.items():
            rows[row[0]] = {
                "chains": audit(self.bundle, row),
                "bytes": len(pair["gcode"]),
                "gcode": hashlib.sha256(pair["gcode"]).hexdigest(),
                "bgcode": hashlib.sha256(pair["bgcode"]).hexdigest(),
            }
        self.enterContext(patch.dict(snapshot.MEASURED, rows=rows))
        pins = {
            row[0]: {mode: hashlib.sha256(snapshot.header(row, mode) + data).hexdigest()
                     for mode, data in pair.items()}
            for row, pair in self.results.items()
        }
        self.enterContext(patch.dict(snapshot.SNAPSHOTS, pins))

    def tearDown(self):
        self.assertNotIn("PRIVATE", self.report.getvalue())
        self.assertNotIn("opaque", self.report.getvalue())

    @staticmethod
    def expected_inventory():
        expected = []
        for model, *_ in STOCK:
            fields = (
                ("start_gcode", "scalar", b"PRIVATE\n::error::\0"),
                ("end_gcode", "scalar", b""),
                ("start_filament_gcode", "0", b""),
                ("end_filament_gcode", "0", model.encode() + b"opaque;\n{1+2}"),
                ("before_layer_gcode", "scalar", "µ\r\n".encode()),
                ("layer_gcode", "scalar", b"\xff\0 "),
            )
            expected.extend(
                f"stock template {model} {mode} key={key} slot={slot} "
                f"bytes={len(value)} sha256={hashlib.sha256(value).hexdigest()}"
                for mode in ("gcode", "bgcode") for key, slot, value in fields
            )
        return expected

    def test_snapshot_inventory_hashes_exact_string_bytes_including_empty_slots(self):
        snapshot.exercise(self.bundle, self.results)
        expected = self.expected_inventory()
        lines = self.report.getvalue().splitlines()
        self.assertEqual([line for line in lines if line.startswith("stock template ")], expected)
        self.assertEqual(lines[-36:], expected)

    def test_changed_effective_template_blocks_snapshot_and_entire_browser_transfer(self):
        # Even a newly measured setting and matching envelope must not
        # implicitly replace the separately reviewed field inventory.
        row = STOCK[-1]
        for mode in ("gcode", "bgcode"):
            self.results[row][mode] = self.results[row][mode].replace(b"PRIVATE", b"CHANGED")
        self.pin_synthetic_records()
        transfer = io.BytesIO()
        for output in (None, transfer):
            with self.assertRaisesRegex(ValueError, "template inventory"):
                snapshot.exercise(self.bundle, self.results, output)
        self.assertEqual(transfer.getvalue(), b"")
        self.assertNotIn("stock template ", self.report.getvalue())
        self.assertNotIn("CHANGED", self.report.getvalue())

    def test_no_inventory_on_late_envelope_or_payload_drift(self):
        row = STOCK[-1]
        with patch.dict(snapshot.SNAPSHOTS[row[0]], bgcode="0" * 64):
            transfer = io.BytesIO()
            for output in (None, transfer):
                with self.assertRaisesRegex(ValueError, "snapshot digest"):
                    snapshot.exercise(self.bundle, self.results, output)
            self.assertEqual(transfer.getvalue(), b"")
        data = self.results[row]["bgcode"].replace(b"PRIVATE", b"CHANGED")
        with patch.dict(self.results[row], bgcode=data):
            with self.assertRaisesRegex(ValueError, "settings drift"):
                snapshot.exercise(self.bundle, self.results)
        self.assertNotIn("stock template ", self.report.getvalue())

    def test_inventory_refuses_wrong_template_shapes_even_with_matching_pins(self):
        row = STOCK[-1]
        for key, value in (
            ("start_gcode", None),
            ("end_gcode", words(8, 0, 0, 1)),
            ("layer_gcode", words(0x4003, 0, 1, 0) + text("PRIVATE")),
            ("start_filament_gcode", words(3, 0, 0) + text("PRIVATE")),
            ("end_filament_gcode", words(0x4003, 0, 0)),
            ("end_filament_gcode", words(0x4003, 0, 2) + (words(0) + text("")) * 2),
        ):
            for binary, mode in enumerate(("gcode", "bgcode")):
                options = settings(row, binary, keys=374)
                if value is None:
                    options["other_key"] = options.pop(key)
                else:
                    options[key] = value
                self.results[row][mode] = encode(options)
            self.pin_synthetic_records()
            with self.assertRaisesRegex(ValueError, key):
                snapshot.exercise(self.bundle, self.results)
        self.assertNotIn("stock template ", self.report.getvalue())

    def test_fingerprint_requires_one_complete_non_nullable_string_record(self):
        valid = words(3, 0, 0) + text("PRIVATE")
        for bad in (valid[:-1], valid + b"x", words(3, 1, 0) + text(""), words(3, 0, 1)):
            with self.assertRaises(ValueError):
                snapshot.template_fingerprint("start_gcode", 3, bad)

    def test_round_trip_one_selection_at_a_time(self):
        transfer = io.BytesIO()
        snapshot.exercise(self.bundle, self.results, transfer)
        transfer.seek(0)
        self.assertEqual(self.report.getvalue().count("snapshotSha256="), 6)
        self.assertNotIn("stock template ", self.report.getvalue())
        for row, pair in self.results.items():
            for mode, data in pair.items():
                packet = snapshot.generate(row, mode, data)
                self.assertLessEqual(len(packet), 32 * 1024)
                self.assertEqual(packet.count(b"PRIVATE"), 1)
                selected, _ = snapshot.select(row, mode, packet)
                self.assertEqual(selected, data)
                for frame in (packet, data):
                    self.assertEqual(transfer.read(4), words(len(frame)))
                    self.assertEqual(transfer.read(len(frame)), frame)
        self.assertEqual(transfer.read(), b"")

    def test_reject_wrong_row_format_unknown_and_incompatible_requests(self):
        row = STOCK[1]
        packet = snapshot.generate(row, "gcode", self.results[row]["gcode"])
        for request, mode in (
            (row, "bgcode"), (row, "other"), (STOCK[0], "gcode"),
            (("unknown", *row[1:]), "gcode"),
            ((*row[:2], STOCK[0][2], row[3]), "gcode"),
            ((*row[:3], "Prusament PLA @HF0.4"), "gcode"),
        ):
            with self.assertRaises(ValueError):
                snapshot.select(request, mode, packet)

    def test_reject_changed_source_and_inherited_settings(self):
        snapshot.verify_sources(self.bundle)
        with patch.dict(self.bundle["vendor"], config_version="other"):
            with self.assertRaisesRegex(ValueError, "provenance"):
                snapshot.verify_sources(self.bundle)
        with patch.dict(self.bundle["print:base"], setting="changed"):
            with self.assertRaisesRegex(ValueError, "inheritance"):
                snapshot.verify_sources(self.bundle)

    def test_reject_comparison_stream_metadata_changes_and_payload_drift(self):
        row = STOCK[0]
        data = self.results[row]["bgcode"]
        packet = snapshot.generate(row, "bgcode", data)
        altered = data.replace(b"PRIVATE", b"CHANGED")
        forged = packet.replace(data, altered).replace(
            snapshot.digest(data).encode(), snapshot.digest(altered).encode()
        )
        for bad in (
            stream(), data, forged, packet[:-1], packet + b"x", packet + bytes(snapshot.LIMIT),
            packet.replace(b"linux/arm64", b"linux/amd64"),
            packet.replace(b"PrusaResearch.ini", b"other.ini"),
            packet.replace(b'"nozzleMicrons":400', b'"nozzleMicrons":600'),
            packet.replace(b'"overrides":{}', b'"overrides":{"x":1}'),
            packet.replace(b"PRIVATE", b"CHANGED"),
        ):
            with self.assertRaises(ValueError):
                snapshot.select(row, "bgcode", bad)
        with self.assertRaisesRegex(ValueError, "overflow"):
            snapshot.generate(row, "bgcode", bytes(snapshot.LIMIT))
        with self.assertRaisesRegex(ValueError, "settings drift"):
            snapshot.generate(row, "bgcode", altered)

    def test_typed_identity_is_checked_even_if_a_reference_is_misassigned(self):
        row = STOCK[1]
        data = self.results[row]["bgcode"]
        reference = snapshot.MEASURED["rows"][row[0]]
        with patch.dict(reference, gcode=snapshot.digest(data)):
            with self.assertRaisesRegex(ValueError, "effective binary_gcode"):
                snapshot.generate(row, "gcode", data)
        partial = encode(settings(row, 0))
        with patch.dict(reference, gcode=snapshot.digest(partial), bytes=len(partial)):
            with self.assertRaisesRegex(ValueError, "incomplete"):
                snapshot.generate(row, "gcode", partial)
