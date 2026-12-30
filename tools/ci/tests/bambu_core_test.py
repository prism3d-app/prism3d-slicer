"""Offline controls for the fixed Bambu factory and archive comparison."""

import unittest
from importlib import import_module

compare = import_module("engines.bambu-studio.core.compare")


class WallComparison(unittest.TestCase):
    layer = "; CHANGE_LAYER\n; Z_HEIGHT: 0.2\n; LAYER_HEIGHT: 0.2\n"
    box = """; OBJECT_ID: 47
; FEATURE: Outer wall
G1 F3000
G1 X1.124 Y3 E.1
G1 X1.124 Y1 E.1
G1 X3 Y1 E.1
G1 X3 Y2.94 E.1
; WIPE_START
G1 X0 Y0 E-.1
"""
    outer = ("Outer", 112358, 100000, 300000, 300000)

    @staticmethod
    def part(slot, wall):
        return {
            "filament": slot,
            "layers": [{"z": 20000, "height": 20000, "walls": [wall]}],
        }

    def test_p1s_nozzle_offset_is_not_a_plate_translation(self):
        source = [self.part(1, ["Outer", 112358, 300000, 300000, 500000])]
        gcode = self.layer + self.box
        self.assertEqual(compare.compare_walls(source, gcode, ["0x2"]), 1)
        with self.assertRaisesRegex(ValueError, "wall mismatch"):
            compare.compare_walls(source, gcode, ["0x0"])

    def test_pair_follows_labels_not_visit_order(self):
        source = [
            self.part(1, self.outer),
            self.part(2, ["Inner", *self.outer[1:]]),
        ]
        second = self.box.replace("47", "58").replace("Outer", "Inner")
        gcode = "; model label id: 47,58\n" + self.layer + second + self.box
        self.assertEqual(compare.compare_walls(source, gcode, ["0x0"]), 2)
        for change in ("58,47", "47,47", "47,59"):
            with self.subTest(change=change), self.assertRaises(ValueError):
                compare.compare_walls(source, gcode.replace("47,58", change), ["0x0"])

    def test_refuse_wrong_grid_assignment_role_and_incomplete_walls(self):
        source = [self.part(1, self.outer)]
        gcode = self.layer + self.box
        for before, after in (
            ("Z_HEIGHT: 0.2", "Z_HEIGHT: 0.201"),
            ("LAYER_HEIGHT: 0.2", "LAYER_HEIGHT: 0.1"),
            ("Outer", "Inner"),
            ("X1.124", "X1.123"),
            ("E.1", "E0"),
            ("G1 X3 Y1 E.1", ""),
            (self.layer, ""),
            (self.box, self.box * 2),
            (gcode, gcode * 2),
        ):
            with self.subTest(before=before), self.assertRaises(ValueError):
                compare.compare_walls(source, gcode.replace(before, after), ["0x0"])
        with self.assertRaisesRegex(ValueError, "filament"):
            compare.compare_walls([self.part(2, self.outer)], gcode, ["0x0"])


class FactoryComparison(unittest.TestCase):
    def setUp(self):
        self.export = {
            "printer_model": "Bambu Lab H3C",
            "printer_settings_id": "H3C",
            "print_settings_id": "Standard",
            "filament_settings_id": ["Basic", "Matte"],
            "filament_ids": ["GFA00", "GFA01"],
            "filament_self_index": ["1", "1", "2", "2"],
            "filament_colour": ["#000000", "#FFFFFF"],
            "flush_volumes_matrix": ["0", "900", "90", "0"],
            "extruder_nozzle_count": ["9"],
            "extruder_offset": ["0x0"],
            "extruder_nozzle_volume_type": ["Standard"] * 7 + ["TPU285", "Standard"],
            "extruder_nozzle_diameter": ["0.4"],
            "extruder_nozzle_stats": [],
            "ams_nozzle_idx": ["0"],
        }
        self.native = self.export | {
            "extruder_nozzle_stats": ["Standard#8|TPU285#1"],
            "extruder_nozzle_stats_new": ["Standard#8|TPU285#1"],
            "extruder_nozzle_diameter": ["0.4"] * 9,
        }
        self.project = self.native | {
            "ams_nozzle_idx": ["-1"],
            "extruder_nozzle_stats": ["Standard#9"],
        }

    def test_differences_preserve_absence_and_vector_order(self):
        self.assertEqual(
            compare.differences(
                {"rack": [1, 0], "source": [], "same": "1"},
                {"rack": [0, 1], "release": [], "same": "1"},
            ),
            {"onlySource": ["source"], "onlyRelease": ["release"], "changed": ["rack"]},
        )

    def test_factory_leaf_uses_the_system_selection_and_unique_inherited_id(self):
        leaf = {"name": "Matte", "version": "test", "from": "system"}

        def prepare(preset, project):
            native = {"H3C_matte": preset, "pair": project}
            return compare.cli_leaf(native, "H3C", "matte", "Matte", "test")

        self.assertEqual(
            prepare(leaf, self.native),
            leaf | {"type": "filament", "filament_id": "GFA01"},
        )
        for change in ({"from": "user"}, {"version": "other"}, {"name": "Basic"}):
            with (
                self.subTest(change=change),
                self.assertRaisesRegex(ValueError, "leaf"),
            ):
                prepare(leaf | change, self.native)
        for change in (
            {"filament_ids": ["GFA00"]},
            {"filament_settings_id": ["Basic", "Basic"]},
            {"filament_settings_id": ["Matte", "Matte"]},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                prepare(leaf, self.native | change)

    def test_agreement_between_release_outputs_cannot_mask_source_drift(self):
        for key, value in (
            ("filament_ids", ["GFA01", "GFA00"]),
            ("filament_self_index", ["1", "2"]),
            ("flush_volumes_matrix", ["0", "90", "900", "0"]),
            ("extruder_nozzle_volume_type", ["Standard"] * 9),
            ("extruder_nozzle_count", ["8"]),
            ("extruder_offset", ["0x2"]),
        ):
            change = {key: value}
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                compare.check_project(
                    self.native, self.export | change, self.project | change
                )

    def test_h3c_legacy_count_is_not_the_current_rack(self):
        compare.check_project(self.native, self.export, self.project)
        for change in (
            {"extruder_nozzle_stats": ["Standard#8|TPU285#1"]},
            {"extruder_nozzle_stats_new": ["Standard#9"]},
            {"extruder_nozzle_diameter": ["0.4"]},
            {"ams_nozzle_idx": ["0"]},
            {"machine_end_gcode": "changed"},
        ):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "3MF"):
                compare.check_project(self.native, self.export, self.project | change)

    def test_p1s_does_not_get_h3c_exceptions(self):
        p1s = self.export | {
            "printer_model": "Bambu Lab P1S",
            "extruder_nozzle_volume_type": ["Standard"],
            "extruder_nozzle_count": ["1"],
        }
        compare.check_project(p1s, p1s, p1s)
        compare.check_source_project(p1s, p1s)
        with self.assertRaisesRegex(ValueError, "3MF"):
            compare.check_project(p1s, p1s, p1s | {"ams_nozzle_idx": ["-1"]})
        with self.assertRaisesRegex(ValueError, "3MF"):
            compare.check_source_project(p1s, p1s | {"ams_nozzle_idx": ["-1"]})

    def test_source_writer_only_changes_dense_rack_and_legacy_summary(self):
        native = self.native | {"extruder_nozzle_slot": list(map(str, range(9)))}
        project = self.project | {"extruder_nozzle_slot": []}
        compare.check_source_project(native, project)
        for key in ("extruder_nozzle_slot", "ams_nozzle_idx", "extruder_nozzle_stats"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                compare.check_source_project(native, project | {key: native[key]})
        for key in ("filament_self_index", "extruder_nozzle_stats_new", "filament_ids"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                compare.check_source_project(native, project | {key: []})
