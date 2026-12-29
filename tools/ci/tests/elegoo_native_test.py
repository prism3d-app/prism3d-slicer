"""Offline invariants for the recorded release runs. No binary or network here."""

import json
import math
import unittest
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory

fixtures = import_module("engines.elegoo-slicer.fixtures")
ROOT = Path(fixtures.__file__).parent


def evidence(target):
    return json.loads((ROOT / f"{target}.json").read_bytes())


class ElegooProfiles(unittest.TestCase):
    def test_inheritance_replaces_arrays_and_rejects_bad_parents(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        folder = root / "profiles/Elegoo"
        folder.mkdir(parents=True)
        base = {"name": "base", "type": "machine", "offset": ["1", "2"], "speed": "10"}
        leaf = {
            "name": "child",
            "type": "machine",
            "instantiation": "true",
            "inherits": "base",
            "offset": ["0"],
        }
        entries = [{"name": name, "sub_path": name} for name in ("child", "base")]
        catalog = {"machine_list": entries}
        (folder / "child").write_text(json.dumps(leaf))
        (folder / "base").write_text(json.dumps(base))
        pins = {}
        actual = fixtures.resolve(root, catalog, "machine", "child", pins)
        self.assertEqual(actual, {**leaf, "speed": "10"})
        self.assertEqual(len(pins), 2)
        for bad in ({"inherits": "child"}, {"type": "process"}, {"name": "other"}):
            (folder / "base").write_text(json.dumps({**base, **bad}))
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                fixtures.resolve(root, catalog, "machine", "child", {})
        for invalid in (entries[:1], entries + entries):
            with self.assertRaises(ValueError):
                fixtures.resolve(
                    root, {"machine_list": invalid}, "machine", "child", {}
                )


class ElegooRelease(unittest.TestCase):
    def test_bed_selection_reaches_export_metadata_and_heat_commands(self):
        for target, model in fixtures.MODELS.items():
            record = evidence(target)
            config = record["configuration"]
            effective = record["gcode"]["effective"]
            self.assertEqual(effective["printer_model"], model)
            self.assertEqual(effective["nozzle_diameter"], "0.4")
            self.assertEqual(effective["first_layer_temperature"], "210")
            self.assertEqual(
                config["export"]["printer_settings_id"], model + " 0.4 nozzle"
            )
            self.assertEqual(config["different_keys"], 131 if target == "ECC" else 138)
            self.assertEqual(
                config["leaf_vs_flattened"]["wipe_distance"], [["1"], ["1.2"]]
            )
            self.assertEqual(
                record["gcode"]["layer_z"], ["0.2", "0.4", "0.6", "0.8", "1"]
            )
            for bed, temp in (("textured", "60"), ("cool", "35")):
                run = record["beds"][bed]
                self.assertEqual(run["export_bed"], fixtures.BEDS[bed])
                self.assertEqual(run["effective_bed"], [fixtures.BEDS[bed]])
                self.assertEqual(run["first_layer_bed_temperature"], [temp])
                self.assertIn("M140 S" + temp, run["heat"])
                self.assertIn("M109 S210", run["heat"])
                self.assertNotEqual(run["leaf_only_sha256"], run["flattened_sha256"])

    def test_carbon_single_filament_suppresses_the_tower(self):
        record = evidence("ECC")
        self.assertEqual(
            record["inputs"]["black.stl"], fixtures.digest(fixtures.box(124))
        )
        self.assertEqual(record["triangles"], 12)
        self.assertEqual(record["warnings"], [])
        self.assertEqual(record["configuration"]["export"]["enable_prime_tower"], "1")
        gcode = record["gcode"]
        self.assertEqual(gcode["tools"], ["T0"])
        self.assertEqual(gcode["effective"]["enable_prime_tower"], "0")
        self.assertEqual(
            gcode["positive_e_xy_bounds"]["Outer wall T0"],
            [124.21, 124.21, 131.79, 131.79],
        )
        self.assertEqual(gcode["wipe_count"], 10)
        self.assertEqual(gcode["estimates"]["filament used [g]"], "0.67")

    def test_carbon_2_maps_two_colours_to_one_nozzle_and_flushes_by_direction(self):
        record = evidence("ECC2")
        self.assertEqual(
            record["inputs"]["black.stl"], fixtures.digest(fixtures.box(116))
        )
        self.assertEqual(
            record["inputs"]["white.stl"], fixtures.digest(fixtures.box(132))
        )
        self.assertEqual(record["triangles"], 24)
        self.assertEqual(len(record["warnings"]), 2)
        self.assertIn("SupportSpotsGenerator", record["warnings"][0])
        export = record["configuration"]["export"]
        self.assertEqual(export["filament_colour"], ["#000000", "#FFFFFF"])
        self.assertEqual(export["filament_map"], ["1"])
        self.assertEqual(export["flush_volumes_matrix"], ["0", "900", "187", "0"])
        gcode = record["gcode"]
        self.assertEqual(gcode["effective"]["filament_map"], "1,1")
        self.assertEqual(gcode["effective"]["flush_volumes_matrix"], "0,900,187,0")
        self.assertEqual(gcode["tools"], ["T0", "T0", "T1", "T0", "T1", "T0", "T1"])
        self.assertEqual(gcode["estimates"]["total filament change"], "5")
        self.assertEqual(gcode["estimates"]["filament used [g]"], "1.32, 3.57")
        self.assertEqual(
            gcode["estimates"]["estimated printing time (normal mode)"], "13m 18s"
        )
        bounds = gcode["positive_e_xy_bounds"]
        self.assertLess(bounds["Prime tower T1"][2], bounds["Outer wall T0"][0])
        self.assertLess(bounds["Outer wall T0"][2], bounds["Outer wall T1"][0])
        # Skip initial load and zero-length T0. Compare at the CLI's six significant digits.
        for tool, flush in zip(gcode["tools"][2:], gcode["flush"][2:], strict=True):
            volume = 900 if tool == "T1" else 187
            length = volume / (math.pi * (1.75 / 2) ** 2)
            self.assertEqual(flush.split()[:2], [tool, f"L{length:.6g}"])
