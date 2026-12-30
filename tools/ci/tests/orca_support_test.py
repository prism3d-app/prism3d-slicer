"""Fast negative controls for #20. No release image, worker or printer."""

import hashlib
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.ci.orca_cli.support import ledge, report
from tools.ci.orca_cli.tower import report as tower
from tools.ci.tests.compare_orca_u1_test import control

BED = {
    "code": "1000C001",
    "level": 3,
    "message": "bed_temperature_too_high_than_filament",
    "params": ["0"],
}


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
        self.files = {
            "settings": json.dumps({"temperature_vitrification": ["45"]}),
            "gcode": control().decode().replace("PRINT_START", "PRINT_START\nM190 S55"),
        }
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
        self.tower = self.worker | {
            "messages": {"status": [self.message], "processor": [BED]},
            "delivered": [self.message, {"processor": BED}],
        }
        pins = (
            hashlib.sha256(self.files["settings"].encode()).hexdigest(),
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
            {"sliced_plates": [self.plate | {"processor": [BED]}]},
            {"validation": []},
            {"processor": None},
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

    def test_processor_checks_require_exact_fields_and_used_slots(self):
        self.assertTrue(tower.processor_matches("unsupported", [BED]))
        for change in (
            {"params": ["1"]},
            {"level": 3.0},
            {"level": 1},
            {"message": "different"},
            {"code": "other"},
        ):
            with self.subTest(change=change):
                self.assertFalse(tower.processor_matches("tree", [BED | change]))
        self.assertTrue(tower.processor_matches("dual", [BED | {"params": ["0", "1"]}]))
        for params in ([], ["0"], ["1", "0"], ["0", "0"], [0, 1]):
            with self.subTest(params=params):
                self.assertFalse(
                    tower.processor_matches("dual", [BED | {"params": params}])
                )

    def test_bed_trigger_uses_highest_command_and_depositing_slots(self):
        release = {
            "cli": {"temperatures": ["M104 S220", "M140 S55", "M190 S45", "M140 S0"]},
            "byTool": {"T1": {"Support": 1}, "T0": {"Bottom surface": 1}},
        }
        for values, affected in (
            (["45", "45"], ["0", "1"]),
            (["56", "55"], ["1"]),
            (["0", "56"], []),
        ):
            with self.subTest(values=values):
                settings = json.dumps({"temperature_vitrification": values})
                trigger = tower.bed_trigger(settings, release)
                self.assertEqual(trigger["highestBedC"], 55)
                self.assertEqual(trigger["affectedSlots"], affected)
        for values in ([], "45", ["45", "unknown"], ["45", 45]):
            with self.subTest(values=values), self.assertRaises(ValueError):
                tower.bed_trigger(json.dumps({"temperature_vitrification": values}), release)
        settings = json.dumps({"temperature_vitrification": ["45", "45"]})
        for change in (
            {"byTool": {"T0": {"Bottom surface": 1}}},
            {"cli": {"temperatures": ["M104 S220"]}},
            {"cli": {"temperatures": ["M190 S45", "M140 S55 S0"]}},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                tower.bed_trigger(settings, release | change)

    def test_matching_vectors_without_the_trigger_are_a_separate_disagreement(self):
        settings = json.dumps({"temperature_vitrification": ["56"]})
        pins = hashlib.sha256(settings.encode()).hexdigest(), report.RELEASE["unsupported"][1]
        with patch.dict(report.RELEASE, unsupported=pins):
            cli, native, worker = (
                source | {"settings": settings} for source in (self.cli, self.native, self.tower)
            )
            result = tower.compare_slice("unsupported", cli, native, [BED], [worker, worker])
        self.assertEqual(result["release"]["status"], "match")
        self.assertEqual(result["processor"]["trigger"]["affectedSlots"], [])
        self.assertIn(
            "release inputs do not explain the expected processor parameters", result["blockers"]
        )

    def test_unobserved_processor_is_not_quiet_even_when_all_captures_disappear(self):
        for missing in (None, []):
            worker = self.worker | {
                "messages": {"status": [self.message], "processor": missing},
            }
            with self.subTest(missing=missing):
                result = tower.compare_slice(
                    "unsupported", self.cli, self.native, missing, [worker, worker]
                )
                self.assertEqual(result["status"], "blocked")
                self.assertIn("processor warnings absent from CLI receipt", result["blockers"])
                self.assertFalse(result["processor"]["match"])
                self.assertIsNone(result["processor"]["cli"])
                self.assertEqual(result["processor"]["native"], missing)
                self.assertEqual(result["processor"]["repeat"]["messages"], missing)

    def test_unrecognized_warning_is_preserved_but_cannot_pass(self):
        unknown = BED | {"code": "new", "params": ["1", "0", "1"]}
        native = self.native | {"statuses": [self.status | {"processor": unknown}]}
        result = tower.compare_slice(
            "unsupported", self.cli, native, [BED, unknown], [self.tower, self.tower]
        )
        self.assertEqual(result["processor"]["native"], [BED, unknown])
        self.assertFalse(result["processor"]["match"])
        self.assertFalse(result["release"]["native"]["warningsEqual"])
        self.assertEqual(result["release"]["status"], "blocked")

    def test_processor_and_status_events_cannot_substitute_for_each_other(self):
        event = {"processor": BED}
        worker = self.tower
        messages = worker["messages"]

        def compare(processor, repeat):
            return tower.compare_slice(
                "unsupported", self.cli, self.native, processor, [worker, repeat]
            )

        result = compare([BED], worker)
        self.assertEqual(result["release"]["status"], "match")
        self.assertEqual(result["release"]["plateWarning"], report.CANTILEVER)
        self.assertEqual(result["release"]["warnings"], [self.warning])
        self.assertIsNone(result["validation"]["cli"])
        self.assertIsNone(result["validation"]["worker"])
        self.assertEqual(result["validation"]["native"], "passed (warnings fatal)")
        self.assertIsNone(result["processor"]["cli"])
        self.assertEqual(result["processor"]["trigger"]["affectedSlots"], ["0"])
        self.assertTrue(result["processor"]["match"])
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(
            result["blockers"], ["processor warnings absent from CLI receipt"]
        )
        for native in ([], [BED, BED]):
            self.assertFalse(compare(native, worker)["processor"]["match"])
        for change in (
            {"delivered": [self.message]},
            {"delivered": [self.message, event, event]},
            {"delivered": [event, self.message]},
            {"delivered": [self.message, {"processor": BED | {"level": 3.0}}]},
            {"messages": messages | {"processor": []}},
            {"messages": messages | {"processor": [BED, BED]}},
        ):
            with self.subTest(change=change):
                self.assertFalse(compare([BED], worker | change)["processor"]["match"])
        with self.assertRaises(ValueError):
            compare([BED], worker | {"messages": messages | {"unknown": []}})
        shifted = self.files["gcode"].replace("X40 ", "X40.001 ", 1)
        for change in (
            {"gcode": shifted},
            {"warnings": 0},
            {"messages": messages | {"status": []}, "delivered": [event]},
        ):
            with self.subTest(change=change):
                result = compare([BED], worker | change)
                self.assertEqual(result["release"]["status"], "blocked")
                self.assertTrue(result["processor"]["match"])
