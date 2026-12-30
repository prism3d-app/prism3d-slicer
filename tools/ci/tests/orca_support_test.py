"""Fast negative controls for #20. No release image, worker or printer."""

import hashlib
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.ci.orca_cli.support import ledge, report
from tools.ci.tests.compare_orca_u1_test import control


class LedgeChecks(unittest.TestCase):
    def setUp(self):
        text = report.CANTILEVER
        self.plate = {"id": 1, "triangle_count": 20, "warning_message": text}
        self.warning = {
            "class": "slicing_warning_non_critical",
            "plate_id": 1,
            "text": text,
        }
        self.receipt = {
            "return_code": 0,
            "plate_index": 1,
            "strict_mode": False,
            "error_string": "Success.",
            "warnings": [self.warning],
            "sliced_plates": [self.plate],
        }
        self.files = {"settings": "{}", "gcode": control().decode()}
        self.cli = self.files | {"receipt": json.dumps(self.receipt)}
        self.status = {
            "needSupport": True,
            "nonCritical": True,
            "object": True,
            "text": text,
        }
        self.native = self.files | {"statuses": [self.status]}
        self.message = {
            "kind": "need_support_on",
            "message": text,
            "objects": ["box.stl"],
        }
        self.worker = self.files | {
            "log": [],
            "warnings": 1,
            "messages": [self.message],
            "delivered": [self.message],
        }
        pins = (
            hashlib.sha256(b"{}").hexdigest(),
            report.u1.digest(report.normalized(self.files["gcode"])),
        )
        self.enterContext(patch.dict(report.RELEASE, unsupported=pins, tree=pins))

    def test_mesh_matches_build_input(self):
        pin = Path(ledge.__file__).with_name("mesh.sha256").read_text().split()[0]
        self.assertEqual(hashlib.sha256(ledge.mesh()).hexdigest(), pin)

    def test_exactly_one_expected_warning_on_both_release_channels(self):
        for change in (
            {"strict_mode": True},
            {"return_code": False},
            {"plate_index": 2},
            {"sliced_plates": [self.plate | {"warning_message": ""}]},
            {"sliced_plates": [self.plate | {"triangle_count": 12}]},
            {"sliced_plates": [self.plate, self.plate]},
            {"warnings": []},
            {"warnings": [self.warning, self.warning]},
            {"warnings": [self.warning | {"text": "different"}]},
            {"warnings": [self.warning | {"plate_id": True}]},
            {"warnings": [self.warning | {"class": "config_value_substituted"}]},
        ):
            cli = self.cli | {"receipt": json.dumps(self.receipt | change)}
            with self.subTest(change=change), self.assertRaises(ValueError):
                report.verified_release("unsupported", cli)
        with self.assertRaisesRegex(ValueError, "warning channels"):
            report.verified_release("tree", self.cli)

    def test_release_substitution_cannot_create_a_match(self):
        for field in self.files:
            change = {field: self.files[field] + "\n"}
            with (
                self.subTest(field=field),
                self.assertRaisesRegex(ValueError, "unexpected CLI"),
            ):
                report.compare_slice(
                    "unsupported",
                    self.cli | change,
                    self.native | change,
                    [self.worker | change] * 2,
                )

    def test_each_path_must_preserve_the_warning(self):
        for field in ("messages", "delivered"):
            for messages in (
                [],
                [self.message, self.message],
                [self.message | {"objects": []}],
                [self.message | {"message": "other"}],
                [self.message | {"kind": "validation"}],
            ):
                with self.subTest(field=field, messages=messages):
                    self.assertFalse(
                        report.worker_warnings(
                            "unsupported", self.worker | {field: messages}
                        )
                    )
        self.assertFalse(
            report.worker_warnings("unsupported", self.worker | {"warnings": True})
        )
        self.assertFalse(report.worker_warnings("tree", self.worker))
        for field in ("needSupport", "nonCritical", "object", "text"):
            with self.subTest(field=field):
                self.assertFalse(
                    report.native_warnings(
                        "unsupported", [self.status | {field: False}]
                    )
                )

    def test_repeat_and_native_are_gated_even_when_first_worker_matches(self):
        def compare(native, repeat):
            return report.compare_slice(
                "unsupported", self.cli, native, [self.worker, repeat]
            )

        self.assertEqual(compare(self.native, self.worker)["status"], "match")
        self.assertEqual(
            compare(self.native | {"statuses": []}, self.worker)["status"], "blocked"
        )
        shifted = self.files["gcode"].replace("X40 ", "X40.001 ", 1)
        for change in (
            {"delivered": []},
            {"log": ["unexpected"]},
            {"settings": "{}\n"},
            {"gcode": shifted},
            {"gcode": self.files["gcode"].replace("91.97", "91.98")},
        ):
            with self.subTest(change=change):
                result = compare(self.native, self.worker | change)
                self.assertEqual(result["status"], "blocked")
                self.assertTrue(result["worker"]["match"])
                self.assertFalse(result["repeat"]["match"])

    def test_support_requires_extrusion_under_the_selected_tool(self):
        tag = ";TYPE:Bottom surface"
        text = self.files["gcode"].replace(tag, "T1\n;TYPE:Support", 1)
        text = text.replace(tag, "T0\n" + tag, 1)
        for command, expected in (("X40 Y30 E.123", 1), ("X40 Y30", 0), ("E.123", 0)):
            with self.subTest(command=command):
                lines = report.normalized(text.replace("X40 Y30 E.123", command, 1))
                # Another real deposit keeps this layer printable in the control.
                lines.insert(lines.index("T1"), "G1 X1 Y1 E.1 F2400")
                counts = report.deposits(report.plan("tree", lines))
                self.assertEqual(counts.get("T1", {}).get("Support", 0), expected)
                self.assertNotIn("Support", counts["T0"])
