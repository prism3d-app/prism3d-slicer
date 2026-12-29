"""Synthetic release controls; no Docker or release installation required."""

import hashlib
import json
import unittest
from unittest.mock import patch

from tools.ci.orca_cli.candidate import report
from tools.ci.tests.compare_orca_u1_test import control


class ReleaseSlice(unittest.TestCase):
    def setUp(self):
        self.plate = {"id": 1, "triangle_count": 12, "warning_message": ""}
        self.receipt = {
            "return_code": 0,
            "plate_index": 1,
            "sliced_plates": [self.plate],
            "warnings": [],
        }
        self.gcode = control().decode()
        settings = '{"flush_multiplier":["0.3","1"]}'
        files = {"settings": settings, "gcode": self.gcode}
        self.cli = files | {"receipt": json.dumps(self.receipt)}
        self.worker = files | {"log": [], "warnings": 0}
        digest = report.u1.digest(report.normalized(self.gcode))
        self.enterContext(patch.dict(report.RELEASE, original=digest))
        self.enterContext(
            patch.object(
                report.compare, "CLI", hashlib.sha256(settings.encode()).hexdigest()
            )
        )

    def test_release_pins_are_independent_of_candidate(self):
        for field in ("settings", "gcode"):
            changed = {field: self.cli[field] + "\n"}
            with (
                self.subTest(field=field),
                self.assertRaisesRegex(ValueError, "unexpected CLI"),
            ):
                report.compare_slice(
                    "original", self.cli | changed, self.worker | changed
                )

    def test_warning_channels_and_incomplete_or_wrong_plate(self):
        for change in (
            {"return_code": 1},
            {"plate_index": True},
            {"warnings": [{"class": "config_value_substituted"}]},
            {"warnings": [{"class": "slicing_warning_non_critical"}]},
            {"sliced_plates": []},
            {"sliced_plates": [self.plate, self.plate]},
            {"sliced_plates": [self.plate | {"triangle_count": 28}]},
            {"sliced_plates": [self.plate | {"warning_message": "warning"}]},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                report.check_receipt(self.receipt | change, 12)
        for field in ("warnings", "sliced_plates"):
            with self.assertRaises(KeyError):
                report.check_receipt(
                    {k: v for k, v in self.receipt.items() if k != field}, 12
                )

    def test_only_timestamp_is_ignored(self):
        later = self.worker | {"gcode": self.gcode.replace("00:00:00", "12:34:56")}
        result = report.compare_slice("original", self.cli, later)
        self.assertEqual(result["status"], "match")
        self.assertEqual(result["cli"]["tools"], ["T0"])
        self.assertEqual(result["cli"]["temperatures"], ["M104 T0 S220"])
        self.assertEqual(result["cli"]["travel"], 15)
        self.assertEqual(result["cli"]["deposits"], 15)
        for change in (
            {"settings": "{}"},
            {"warnings": 1},
            {"warnings": False},
            {"log": ["unexpected"]},
        ):
            self.assert_blocked(change)
        for old, new in (
            ("F2719", "F2719.001"),
            ("X40", "X40.001"),
            ("E.123", "E.124"),
            ("M104 T0 S220", "M104 T0 S230"),
            ("T0\n", "T1\n"),
            ("91.97", "91.98"),
            ("Textured PEI Plate", "Cool Plate"),
            (";TYPE:Bottom surface", ";WIPE_START"),
        ):
            with self.subTest(old=old):
                self.assert_blocked({"gcode": self.gcode.replace(old, new, 1)})

    def assert_blocked(self, change):
        result = report.compare_slice("original", self.cli, self.worker | change)
        self.assertEqual(result["status"], "blocked")
