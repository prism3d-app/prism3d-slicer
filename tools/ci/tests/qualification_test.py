"""Reduced controls only. They must not be usable as a U1 qualification report."""

import json
import unittest
from dataclasses import replace

from qualification.comparisons import gate, orca, u1
from tools.ci.tests.compare_orca_u1_test import control


def fixture() -> bytes:
    # Preserve the existing small 15-layer proof, with real scope markers
    # and two explicit perimeter endpoints for the independent XY check.
    lines = control().decode().splitlines()
    i = 0
    result = []
    for line in lines:
        if line == ";LAYER_CHANGE":
            result += [line, f";Z:{(25 + 20 * i) / 100:.2f}"]
            i += 1
        elif line == ";TYPE:Bottom surface":
            result.extend(
                [
                    f";TYPE:{orca.FEATURES[(i - 1) % 5]}",
                    "G1 F2400",
                    "G1 X33.21 Y27.21 E.1",
                    "G1 X42.79 Y34.79 E.1",
                ]
            )
        elif line == "M83":
            result += ["M190 S55", "T0", "T0", line]
        elif line == "; curr_bed_type = Textured PEI Plate":
            result += [f"; {key} = {value}" for key, value in orca.CONFIG.items()]
        else:
            result.append(line)
    return "\n".join(result).encode()


def decode(data):
    return orca.decode("original", data)


class Comparisons(unittest.TestCase):
    def setUp(self):
        self.data = fixture()
        self.scope = gate.Subject(
            "test",
            "0",
            "1" * 40,
            "test printer",
            400,
            gate.sha(b"profiles"),
            gate.sha(b"mesh"),
            "gcode",
            orca.FEATURES,
        )
        native = gate.Build("test-native", gate.sha(b"core"), gate.sha(b"recipe"))
        worker = gate.Build("test-serial", gate.sha(b"wasm"), gate.sha(b"patches"))
        self.case = gate.Case(
            self.scope,
            native,
            worker,
            gate.sha(decode(self.data).normalized),
            gate.sha(b"selected"),
            len(self.data) + 256,
        )
        self.native = gate.Capture(self.scope, native, self.data, b"selected", ())
        self.worker = replace(self.native, build=worker)
        self.resources = gate.Resources(
            worker, frozenset([self.scope]), gate.sha(b"resource test"), True
        )

    def compare(self, **changes):
        return gate.compare(
            self.case, self.native, replace(self.worker, **changes), self.worker, decode
        )

    def test_time_only_change_is_not_raw_repeatability(self):
        row = self.compare(output=self.data.replace(b"00:00:00", b"00:00:01"))
        self.assertEqual(row["status"], "match")
        self.assertFalse(row["rawRepeatable"])
        self.assertTrue(row["normalizedRepeatable"])
        self.assertEqual(row["runs"]["browser"]["bytes"], len(self.data))
        json.dumps(row, allow_nan=False)

    def test_no_relabeling_or_cross_distributions(self):
        for key, changed in (
            ("distribution", "other"),
            ("commit", "2" * 40),
            ("release", "1"),
            ("printer", "wrong"),
            ("nozzle_um", 600),
            ("format", "bgcode"),
            ("profiles_sha256", gate.sha(b"new parent")),
            ("fixture_sha256", gate.sha(b"translated")),
            ("features", ("other",)),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.compare(subject=replace(self.scope, **{key: changed}))
        for key, changed in (
            ("runtime", "threaded"),
            ("artifact_sha256", gate.sha(b"variant")),
            ("recipe_sha256", gate.sha(b"new patch")),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.compare(build=replace(self.case.browser, **{key: changed}))
        with self.assertRaises(ValueError):
            replace(self.case, native=self.case.browser)
        with self.assertRaises(ValueError):
            gate.compare(self.case, self.worker, self.worker, self.worker, decode)

    def test_no_approval_for_missing_or_changed_evidence(self):
        for change in (
            {"warnings": ("unsupported",)},
            {"warnings": None},
            {"settings": None},
            {"settings": b"other"},
            {"output": self.data.replace(b"F2719", b"F2720", 1)},
        ):
            with self.subTest(change=list(change)):
                self.assertEqual(self.compare(**change)["status"], "blocked")
                bad = replace(self.worker, **change)
                self.assertEqual(
                    gate.compare(self.case, self.native, self.worker, bad, decode)[
                        "status"
                    ],
                    "blocked",
                )
        self.assertEqual(self.compare()["status"], "match")

    def test_wrong_height_tool_temperature_placement_and_output_bounds(self):
        for before, after in (
            (b";Z:0.25", b";Z:0.26"),
            (b"T0\n", b"T1\n"),
            (b"M190 S55", b"M190 S60"),
            (b"X33.21", b"X34.21"),
            (b"; enable_support = 0", b"; enable_support = 1"),
            (b";TYPE:Inner wall", b";TYPE:Support"),
            (b"00:00:00", b"00:00:00 injected"),
        ):
            with self.subTest(before=before), self.assertRaises(ValueError):
                self.compare(output=self.data.replace(before, after))
        for data in (b"", self.data + b" " * 257):
            with self.assertRaises(ValueError):
                self.compare(output=data)

    def test_estimate_extrusion_infill_and_non_motion_commands_are_exact(self):
        for before, after in (
            (b"91.97", b"91.98"),
            (b"0.27", b"0.28"),
            (b"1m 30s", b"1m 31s"),
            (b"E.123", b"E.124"),
            (b"X41.993", b"X41.994"),
            (b"PRINT_END", b"M112\nPRINT_END"),
            (b";TYPE:Sparse infill", b";TYPE:Custom"),
        ):
            with self.subTest(before=before):
                result = self.compare(output=self.data.replace(before, after))
                self.assertEqual(result["status"], "blocked")
                self.assertFalse(result["normalizedRepeatable"])

    def test_two_identical_wrong_results_do_not_pass(self):
        broken = self.data.replace(b";TYPE:Outer wall", b";TYPE:Custom")
        a = replace(self.native, output=broken)
        b = replace(self.worker, output=broken)
        row = gate.compare(self.case, a, b, b, decode)
        self.assertIn("native: export differs from reviewed reference", row["reasons"])
        self.assertIn("repeat: missing Outer wall", row["reasons"])

    def test_matrix_needs_every_reference_and_matching_resource_evidence(self):
        second = replace(
            self.case,
            native=replace(self.case.native, artifact_sha256=gate.sha(b"cli")),
        )
        required = {"core": self.case, "release": second}
        release = replace(self.native, build=second.native)
        rows = {
            "core": self.compare(),
            "release": gate.compare(second, release, self.worker, self.worker, decode),
        }
        self.assertEqual(gate.assess(required, rows, self.resources)["status"], "match")
        for missing in ({}, {"core": rows["core"]}, {**rows, "release": rows["core"]}):
            with self.assertRaises(ValueError):
                gate.assess(required, missing, self.resources)
        for resource in (
            None,
            replace(self.resources, passed=False),
            replace(self.resources, browser=self.case.native),
            replace(self.resources, subjects=frozenset()),
        ):
            self.assertEqual(gate.assess(required, rows, resource)["status"], "blocked")
        rows["core"] = self.compare(warnings=None)
        self.assertEqual(
            gate.assess(required, rows, self.resources)["blocked"], ["core"]
        )

    def test_unobserved_warning_channel_is_not_quiet(self):
        capture = u1.browser(self.case, {"gcode": "fixture", "log": []})
        self.assertIsNone(capture.warnings)
        self.assertIsNone(capture.settings)
        with self.assertRaises(ValueError):
            u1.browser(self.case, {"gcode": "fixture", "log": [], "warnings": False})


class OtherFormat(unittest.TestCase):
    def test_support_required_by_an_independent_decoder(self):
        # The generic gate must not assume the stock U1's support-free G-code.
        def inspect(data):
            model = json.loads(data)
            roles = model["deposition"]
            present = tuple(key for key, count in roles.items() if count > 0)
            return gate.Inspection(data, gate.sha(b"effective"), present, model)

        model = {
            "dimensions": [12, 15, 7],
            "deposition": {"walls": 8, "infill": 3, "supports": 2},
            "travel": 10,
            "tools": [0],
            "temperatures": [210],
            "estimates": {"grams": 1, "seconds": 90},
            "speeds": [1800],
        }
        data = json.dumps(model).encode()
        scope = gate.Subject(
            "second",
            "1.0",
            "f" * 40,
            "other",
            600,
            gate.sha(b"catalog"),
            gate.sha(b"overhang"),
            "test-json",
            ("walls", "infill", "supports"),
        )
        native = gate.Build("linux", gate.sha(b"native"), gate.sha(b"build"))
        worker = gate.Build("wasm", gate.sha(b"worker"), gate.sha(b"recipe"))
        case = gate.Case(
            scope, native, worker, gate.sha(data), gate.sha(b"settings"), 1024
        )
        reference = gate.Capture(scope, native, data, b"settings", ())
        first = replace(reference, build=worker)
        self.assertEqual(
            gate.compare(case, reference, first, first, inspect)["status"], "match"
        )
        model["deposition"]["supports"] = 0
        repeat = replace(first, output=json.dumps(model).encode())
        row = gate.compare(case, reference, first, repeat, inspect)
        self.assertIn("repeat: missing supports", row["reasons"])
        del model["temperatures"]
        with self.assertRaisesRegex(ValueError, "temperatures"):
            gate.compare(
                case,
                reference,
                first,
                replace(first, output=json.dumps(model).encode()),
                inspect,
            )


class Limits(unittest.TestCase):
    def test_incomplete_swapped_or_leaking_recovery_is_not_evidence(self):
        def session(target):
            fields = {"browser": "chromium", "target": target, "suite": "frozen"}
            box = dict(fields, event="box", outcome="returned", outputBytes=100)
            nine = dict(fields, event="nine", retained=True, outputBytes=0)
            return [
                dict(
                    fields,
                    event="ready",
                    architecture="arm64",
                    chromium="161.0.8219.4",
                    deadlineMs=60000,
                ),
                dict(nine, outcome="deadline", elapsedMs=60001, closedMs=61000),
                box,
                dict(nine, outcome="cancelled"),
                box.copy(),
                dict(box, event="short"),
                dict(fields, event="closed"),
            ]

        rows = session("browser") + session("browser-fine")
        self.assertEqual(u1.frozen_limits(rows)["stock"]["status"], "blocked")
        with self.assertRaises(ValueError):
            u1.frozen_limits(rows[:-1])
        for index, changes in (
            (0, {"architecture": "x64"}),
            (1, {"elapsedMs": 12}),
            (2, {"outputBytes": 0}),
            (3, {"outputBytes": 1}),
            (4, {"event": "short"}),
            (6, {"event": "failed"}),
            (7, {"target": "browser"}),
            (10, {"retained": False}),
        ):
            bad = rows.copy()
            bad[index] = {**bad[index], **changes}
            with self.subTest(index=index), self.assertRaises(ValueError):
                u1.frozen_limits(bad)
