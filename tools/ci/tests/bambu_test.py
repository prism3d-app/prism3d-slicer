"""Synthetic admission controls. The isolated release replay is opt-in."""

import hashlib
import json
import unittest
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock
from xml.etree import ElementTree as ET
from zipfile import ZipFile

presets = import_module("engines.bambu-studio.presets")
evidence = import_module("engines.bambu-studio.evidence")
comparison = import_module("engines.bambu-studio.compare-sdk")
archives = import_module("engines.bambu-studio.stock.verify_archives")
infill = import_module("engines.bambu-studio.infill_trace")


class InfillTrace(unittest.TestCase):
    native = (
        b"G3 Z.6 I1 J0 P1\nG1 X134 Y137 Z.6\nG1 Z.2\nG1 E.6\n"
        b"; FEATURE: Bottom surface\nG1 F1877\nM204 S500\n"
        b"G1 X135 Y137 E.10\nM73 P95 R0\nG1 X135 Y138 E.11\n; WIPE_START\nG1 X134 Y138 E-.57\n"
    )
    reflected = (
        b"G1 X133 Y138 Z.6\nG1 Z.2\nG1 E.6\n; FEATURE: Bottom surface\n"
        b"G1 X133 Y139 E.11\nG1 X134 Y139 E.10\n"
    )

    def test_reflection_includes_travel_entry_and_keeps_extrusion_differences(self):
        result = infill.diagnose(self.native, self.reflected)
        self.assertEqual(result["xy"], "diagonal-reflection")
        self.assertEqual(result["moves"], [2, 2])
        self.assertEqual(result["entryMm"], [["134", "137"], ["133", "138"]])
        self.assertEqual(result["relativeETotalMm"], ["0.21", "0.21"])
        self.assertEqual(result["relativeEDifferences"], [[1, "0.10", "0.11"], [2, "0.11", "0.10"]])
        self.assertEqual(infill.diagnose(self.native, self.native)["xy"], "identical")

    def test_no_rounding_or_missing_segments_are_treated_as_a_reflection(self):
        near = self.reflected.replace(b"X133 Y138", b"X133.001 Y138")
        shorter = self.reflected.replace(b"G1 X134 Y139 E.10\n", b"")
        for variant in (near, shorter):
            with self.subTest(variant=variant):
                self.assertEqual(infill.diagnose(self.native, variant)["xy"], "different")

    def test_unsupported_moves_are_not_reported_as_xy_matches(self):
        reset = self.reflected.replace(b"G1 E.6", b"G92 X0")
        arc = self.reflected.replace(b"G1 X133 Y139 E.11", b"G3 X133 Y139 I1 E.11")
        for variant in (reset, arc):
            with self.subTest(variant=variant):
                self.assertEqual(infill.diagnose(self.native, variant)["status"], "unavailable")


class SdkComparison(unittest.TestCase):
    def test_keeps_numeric_changes_and_missing_commands(self):
        native = evidence.executable_lines(b"; build time\nG29 I8 J8\nG1 X1 E.1 ; wall\n")
        browser = evidence.executable_lines(b"  G29 I8.00001 J8.00001\n")
        self.assertEqual(
            comparison.compare_commands(native, browser),
            {"native": 2, "browser": 1, "different": 2,
             "first": [1, "G29 I8 J8", "G29 I8.00001 J8.00001"]},
        )
        self.assertEqual(comparison.compare_commands(native, native)["different"], 0)

    def test_composes_build_and_component_placement(self):
        def translated(x, y, z):
            return ET.Element("instance", {"transform": f"1 0 0 0 1 0 0 0 1 {x} {y} {z}"})

        mesh_origin = (-4, -4, -0.5)
        expected = archives.H3C_ORIGIN
        archives.verify_world_origin(translated(128, 132, 0), translated(4, 4, 0.5), mesh_origin, expected)
        archives.verify_world_origin(translated(0, 0, 0), translated(132, 136, 0.5), mesh_origin, expected)
        with self.assertRaisesRegex(ValueError, "lost the requested world-space placement"):
            archives.verify_world_origin(translated(0, 0, 0), translated(128, 136, 0.5), mesh_origin, expected)

    def test_gcode_settings_preserve_variant_rows_and_refuse_duplicates(self):
        def block(data):
            return b"; CONFIG_BLOCK_START\n" + data + b"\n; CONFIG_BLOCK_END\n"

        cli = comparison.gcode_settings(block(b"; bridge_speed = 50,50\n; required_nozzle_HRC = 3"))
        browser = comparison.gcode_settings(block(b"; bridge_speed = 50\n; required_nozzle_HRC = 3"))
        self.assertEqual(comparison.differences(cli, browser)["changed"], {"bridge_speed": ["50,50", "50"]})
        with self.assertRaisesRegex(ValueError, "repeated G-code option"):
            comparison.gcode_settings(block(b"; bridge_speed = 50\n; bridge_speed = 50"))


class Inheritance(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.folder = self.root / "profiles/BBL"
        self.folder.mkdir(parents=True)
        records = [
            {"name": "base", "type": "machine", "values": [1, 2], "keep": "old"},
            {"name": "template", "keep": "fragment", "start": "M100"},
            {
                "name": "leaf",
                "type": "machine",
                "inherits": "base",
                "include": ["template"],
                "values": [3],
            },
        ]
        entries = []
        for record in records:
            name = record["name"]
            (self.folder / name).write_text(json.dumps(record))
            entries.append({"name": name, "sub_path": name})
        self.folder.with_suffix(".json").write_text(
            json.dumps({"machine_list": entries})
        )
        self.catalog = presets.Catalog(self.root)

    def test_parent_includes_then_leaf_without_concatenating_arrays(self):
        self.assertEqual(
            self.catalog.resolve("machine", "leaf"),
            {
                "name": "leaf",
                "type": "machine",
                "values": [3],
                "keep": "fragment",
                "start": "M100",
            },
        )
        self.assertEqual(len(self.catalog.inputs), 4)

    def test_cycle_wrong_type_and_ambiguous_catalog(self):
        for changes in ({"inherits": "leaf"}, {"type": "process"}, {"name": "alien"}):
            (self.folder / "template").write_text(
                json.dumps({"name": "template", **changes})
            )
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.catalog.resolve("machine", "leaf")
        rows = self.catalog.catalog["machine_list"]
        rows.append(rows[-1])
        with self.assertRaises(ValueError):
            self.catalog.resolve("machine", "leaf")
        with self.assertRaises(ValueError):
            self.catalog.read("../outside")

    def test_untrusted_or_incompatible_native_settings_are_not_executed(self):
        preset = {
            "type": "filament",
            "from": "system",
            "instantiation": "true",
            "compatible_printers": ["H3C"],
        }
        presets.validate_leaf(preset, "H3C")
        for change in (
            {"from": "user"},
            {"instantiation": "false"},
            {"compatible_printers": ["P1S"]},
            {"post_process": ["command"]},
            {"plugins": ["external"]},
            {"slicing_pipeline_plugin": ["hook"]},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                presets.validate_leaf(preset | change, "H3C")


class SlicedArchive(unittest.TestCase):
    def test_pair_subset_keeps_order_and_spacing_not_retractions_or_z(self):
        moves = [b"G1 X3.2 E.2", b"G1  Y1   E0.1", b"G1 X3.2 E.2"]
        excluded = [b"G1 X0 E-.1", b"G1 Z.2 E1", b"G1 X1 E0", b"G0 X4", b"G1 E1"]
        lines = [moves[0], *excluded, *moves[1:]]
        indices = list(evidence.positive_xy_indices(lines))
        self.assertEqual(indices, [0, 6, 7])
        self.assertEqual([lines[i] for i in indices], moves)

    def test_matching_extrusions_cannot_mask_heater_or_travel_changes(self):
        archive = Mock()
        commands = b"M104 I0 S173 N0 C\nG1 X2 Y3\nG1 X4 Y5 E.2"
        expected = hashlib.sha256(commands).hexdigest()
        for before, after in ((b"S173", b"S174"), (b"X2", b"X1"), (b"", b"")):
            data = b"; Legal and Compliance Notice\n" + commands.replace(before, after)
            md5 = hashlib.md5(data, usedforsecurity=False).hexdigest().upper()
            archive.read.side_effect = {
                evidence.GCODE: data,
                evidence.GCODE + ".md5": md5.encode(),
            }.__getitem__
            message = "Unreviewed commands" if before else "number of pair"
            with (
                self.subTest(before=before),
                self.assertRaisesRegex(ValueError, message),
            ):
                evidence.check_commands(archive, data, expected, True)
            with self.assertRaisesRegex(ValueError, "embedded"):
                evidence.check_commands(archive, data + b"\n", expected, False)

    def test_wrong_or_missing_nozzle_and_material_assignments(self):
        sequence = {
            "sequence": [1, 2] * 3,
            "nozzle_sequence": [1, 0] * 3,
            "optimal_assignment": [0, 0],
        }
        evidence.check_sequence(sequence, True)
        for key in sequence:
            with self.subTest(key=key), self.assertRaises(ValueError):
                evidence.check_sequence({**sequence, key: [1]}, True)
        with self.assertRaises(ValueError):
            evidence.check_sequence(sequence, False)

    def test_partial_archive_and_extra_plate_are_not_results(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "test.3mf"
        with ZipFile(path, "w") as archive:
            archive.writestr(evidence.GCODE, "fixture")
            archive.writestr("Metadata/plate_2.gcode", "unselected")
        with ZipFile(path) as archive, self.assertRaisesRegex(ValueError, "inventory"):
            evidence.check_members(archive, 1)

    def test_retarget_checks_all_identity_sources(self):
        files = {
            "3D/3dmodel.model": b'<model><metadata name="Application">BambuStudio-test</metadata></model>',
            "Metadata/slice_info.config": b"""<config><plate>
                <metadata key="index" value="1"/><metadata key="outside" value="false"/>
                <metadata key="printer_model_id" value="N10"/>
                <metadata key="filament_maps" value="1"/>
                <filament id="1" tray_info_idx="GFA00" color="#000000"/>
                </plate></config>""",
            "Metadata/model_settings.config": b"""<config><plate>
                <metadata key="plater_id" value="1"/>
                <metadata key="gcode_file" value="Metadata/plate_1.gcode"/>
                <metadata key="filament_maps" value="1"/></plate>
                <object><metadata key="extruder" value="1"/></object></config>""",
        }
        archive = Mock()
        archive.read.side_effect = files.__getitem__

        def verify():
            return evidence.check_identity(
                archive, "N10", "test", ["GFA00"], ["#000000"]
            )

        self.assertEqual(verify()["index"], "1")
        for before, after in (
            (b"BambuStudio-test", b"OrcaSlicer"),
            (b"N10", b"C12"),
            (b"plate_1.", b"plate_2."),
            (b"GFA00", b"GFA01"),
            (b'extruder" value="1', b'extruder" value="2'),
            (b'outside" value="false', b'outside" value="true'),
        ):
            changed = {
                key: value.replace(before, after) for key, value in files.items()
            }
            archive.read.side_effect = changed.__getitem__
            with self.subTest(before=before), self.assertRaises(ValueError):
                verify()
