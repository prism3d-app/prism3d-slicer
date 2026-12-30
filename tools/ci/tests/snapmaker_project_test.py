"""The CLI path must agree without normalizing away factory differences."""

import json
import unittest
from unittest.mock import patch

from qualification.snapmaker import capture, pipeline, project


class ProjectReplay(unittest.TestCase):
    def test_export_is_a_byte_comparison_even_for_equivalent_json(self):
        settings = {
            "compatible_printers_condition": "",
            "inherits_group": [""] * 3,
            "filament_multi_colors": [""],
            "nozzle_volume_type": ["standard"] * 4,
            "overhang_totally_speed": ["10"],
        }
        release = json.dumps(settings).encode()
        self.assertEqual(project.check_export(release, release), settings)
        for wrong in (
            release + b"\n",
            json.dumps(settings, sort_keys=True).encode(),
            json.dumps(settings | {"inherits_group": []}).encode(),
            json.dumps(settings | {"overhang_totally_speed": ["10", "10"]}).encode(),
            json.dumps(settings | {"filament_multi_colors": ["#F2754E"]}).encode(),
        ):
            with self.subTest(wrong=wrong), self.assertRaisesRegex(ValueError, "bytes"):
                project.check_export(wrong, release)

    def test_second_plate_must_match_all_stages_not_just_executable(self):
        stage = {
            "layers": [{"areaNm2": 80_000_000_000_000, "zNm": 250_000}],
            "moves": 818,
            "timelapseCode": 0,
            "warnings": [pipeline.BED_WARNING],
        }
        plates = {"original": b"a", "moved": b"b"}
        source = {"project.json": '{"enable_prime_tower":"1"}'}
        for name, data in plates.items():
            source[name + ".json"] = json.dumps(stage)
            source[name + ".applied.json"] = '{"enable_prime_tower":"0"}'
            source[name + ".gcode"] = data.decode()

        def output(data):
            return {
                "layerZ": ["0.25"],
                "executableSha256": "same",
                "normalizedSha256": capture.digest(data),
            }

        with patch.object(capture, "output", side_effect=output):
            release = source["project.json"].encode()
            project.compare(source, release, plates)
            for key, bad in (
                ("moved.json", json.dumps(stage | {"warnings": []})),
                ("moved.applied.json", '{"enable_prime_tower":"1"}'),
                ("moved.gcode", "a"),
            ):
                with self.subTest(key=key), self.assertRaises(ValueError):
                    project.compare(source | {key: bad}, release, plates)
