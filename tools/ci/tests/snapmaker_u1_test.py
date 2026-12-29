"""Synthetic controls only. The pinned release comparison is opt-in."""

import hashlib
import json
import lzma
import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from qualification.snapmaker import baseline as u1
from qualification.snapmaker import inputs


class ReleaseInputs(unittest.TestCase):
    def test_reject_replacement_before_decoding(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "release.flatpak"
        pin = (4, hashlib.sha256(b"data").hexdigest())
        for data in (b"file", b"dat", b"data\n"):
            path.write_bytes(data)
            with self.subTest(data=data), self.assertRaises(ValueError):
                inputs.checked(path, pin)
        path.write_bytes(b"data")
        self.assertEqual(inputs.checked(path, pin), b"data")

    def test_payload_requires_every_exact_input_across_parts(self):
        bundle = b"header" + lzma.compress(b"one") + b"gap" + lzma.compress(b"two")
        required = {"leaf": b"one", "parent": b"two"}
        inputs.check_payload(bundle, required)
        with self.assertRaisesRegex(ValueError, "parent"):
            inputs.check_payload(bundle, required | {"parent": b"two\n"})
        with self.assertRaisesRegex(ValueError, "truncated"):
            inputs.check_payload(bundle[:-4], required)

    def test_same_model_name_does_not_authorize_foreign_catalog(self):
        snap = inputs.manifest("snapmaker-orca/u1.sha256")
        stock = inputs.manifest("orca/u1.sha256")
        self.assertEqual(len(snap), 17)
        for path in ("Snapmaker.json", f"Snapmaker/machine/{u1.MACHINE}.json"):
            self.assertNotEqual(snap[path], stock[path])
        with self.assertRaisesRegex(ValueError, "Unexpected preset"):
            inputs.presets(
                {"Snapmaker.json": b"foreign"},
                {"Snapmaker.json": snap["Snapmaker.json"]},
            )


class PlateInputs(unittest.TestCase):
    def setUp(self):
        # One synthetic triangle instead of the independently pinned native box.
        self.mesh = bytes(80) + struct.pack("<I12x9f2x", 1, 1, 2, 0, 4, 2, 0, 3, 4, 3)
        digest = hashlib.sha256(self.mesh).hexdigest()
        self.enterContext(patch.dict(u1.verify.MESHES, original=digest))
        self.machine = {
            "printer_model": "Snapmaker U1",
            "printer_variant": "0.4",
            "printable_area": ["0x0", "5x0", "5x5", "0x5"],
            "printable_height": "4",
            "bed_exclude_area": ["0x0"],
            "nozzle_diameter": ["0.4"] * 4,
            "extruder_offset": ["0x0"] * 4,
            "default_bed_type": "Textured PEI Plate",
            "default_print_profile": "test",
            "gcode_flavor": "test",
            **{key: "fixture\n" for key in u1.TEMPLATES},
        }

    def catalog(self):
        records = [
            ("machine_model", "Snapmaker U1", {}),
            ("machine", u1.MACHINE, self.machine),
            ("process", "test", {"layer_height": "0.2", "enable_prime_tower": "1"}),
            ("filament", "base", {key: ["10"] for key in u1.TEMPERATURES}),
            (
                "filament",
                u1.PLA,
                {
                    "inherits": "base",
                    "filament_type": ["PLA"],
                    "textured_plate_temp": ["20"],
                    "filament_start_gcode": [""],
                    "filament_end_gcode": ["\n"],
                },
            ),
        ]
        catalog = {"version": "test"}
        files = {}
        for kind, name, fields in records:
            path = f"{kind}/{name}.json"
            catalog.setdefault(f"{kind}_list", []).append(
                {"name": name, "sub_path": path}
            )
            files[f"Snapmaker/{path}"] = json.dumps(
                {
                    "type": kind,
                    "name": name,
                    "setting_id": name,
                    "compatible_printers": [u1.MACHINE],
                    **fields,
                }
            ).encode()
        files["Snapmaker.json"] = json.dumps(catalog).encode()
        return files

    def test_exact_overlay_and_template_bytes_without_mutating_inputs(self):
        files = self.catalog()
        saved = files.copy()
        selected = u1.selection(files, "test", self.mesh)
        self.assertEqual(selected["fields"]["textured_plate_temp"], ["20"])
        self.assertEqual(
            selected["fields"]["textured_plate_temp_initial_layer"], ["10"]
        )
        self.assertEqual(selected["requestedTool"], 0)
        self.assertEqual(
            selected["templateSha256"]["filament_end_gcode"],
            hashlib.sha256(b"\n").hexdigest(),
        )
        with self.assertRaisesRegex(ValueError, "Broken process"):
            u1.selection(files, "other", self.mesh)
        self.assertEqual(files, saved)

    def test_missing_or_cyclic_parent_is_not_substituted(self):
        files = self.catalog()
        del files["Snapmaker/filament/base.json"]
        with self.assertRaisesRegex(ValueError, "Broken filament"):
            u1.selection(files, "test", self.mesh)
        with self.assertRaisesRegex(ValueError, "Broken machine"):
            u1.overlay({("machine", "x"): {"inherits": "x"}}, "machine", "x")

    def test_refuse_changed_geometry_incompatible_tools_and_out_of_bounds(self):
        with self.assertRaisesRegex(ValueError, "plate"):
            u1.selection(self.catalog(), "test", self.mesh + b"x")
        for key, value, message in [
            ("printable_height", "2", "outside"),
            ("bed_exclude_area", ["2x2"], "exclusions"),
            ("nozzle_diameter", ["0.4"], "Incompatible"),
            ("default_bed_type", "Cool", "Incompatible"),
        ]:
            with (
                self.subTest(key=key),
                patch.dict(self.machine, {key: value}),
                self.assertRaisesRegex(ValueError, message),
            ):
                u1.selection(self.catalog(), "test", self.mesh)
