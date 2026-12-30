"""Offline controls for the fixed Bambu factory and archive comparison."""

import unittest
from importlib import import_module

compare = import_module("engines.bambu-studio.core.compare")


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
        with self.assertRaisesRegex(ValueError, "3MF"):
            compare.check_project(p1s, p1s, p1s | {"ams_nozzle_idx": ["-1"]})
