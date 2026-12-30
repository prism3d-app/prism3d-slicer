"""Blocked H3C pair: #99 landmarks plus synthetic changes, not whole exports."""

import hashlib
import io
import json
import unittest
from contextlib import redirect_stderr
from importlib import import_module
from unittest.mock import Mock, patch

evidence = import_module("engines.bambu-studio.evidence")
transition = import_module("engines.bambu-studio.core.transition")


class TowerControl(unittest.TestCase):
    def test_one_off_bed_input_fits_both_rounded_entries(self):
        crossings = [(222.910, 223.734), (236.110, 236.676)]
        lo, hi, x = transition.shared_control(crossings)
        self.assertAlmostEqual(lo, 1647.645841, places=6)
        self.assertAlmostEqual(hi, 1648.878151, places=6)
        self.assertEqual(x, 1648)
        for y, printed in crossings:
            hit = y + (42.020 - 9.939) * (265 - y) / (x - 9.939)
            self.assertEqual(round(hit, 3), printed)

    def test_no_shared_witness_for_box_centers_or_ambiguous_bins(self):
        for crossings in (
            [(222.910, 234.347), (236.110, 242.922)],
            [(222.910, 223.734), (222.910, 223.734)],
            [(222.910, 222.910)],
        ):
            with self.subTest(crossings=crossings), self.assertRaises(ValueError):
                transition.shared_control(crossings)


def trace(lines):
    return evidence.pair_trace(lines, list(evidence.positive_xy_indices(lines)))


class PairRegression(unittest.TestCase):
    def test_landmarks_belong_to_independent_command_pins(self):
        # Padding exercises offsets only. These samples must never pass the
        # full-stream or extrusion digests in the archive reader.
        for digest, count, first, cooling in (
            (
                "4da749285607bf836fea9011574d9915352dcb66b6a63fb45869e3e18f51449d",
                2770,
                b"M73 P74 R2",
                b"M104 I0 S174 N0 C",
            ),
            (
                "d9df19ef00b61e6a90048767f63ec62bb83669a740abbcf6ef308067cd75e0eb",
                2769,
                b"G1 X130.6 Y135.548 E-.57",
                b"M104 I0 S173 N0 C",
            ),
        ):
            with self.subTest(digest=digest):
                lines = [b"padding"] * count
                lines[405] = first
                lines[-1] = cooling
                evidence.check_landmarks(lines, digest)
                shifted = lines.copy()
                shifted[404], shifted[405] = shifted[405], shifted[404]
                for changed in (lines[1:], shifted):
                    with self.assertRaisesRegex(ValueError, "command drift"):
                        evidence.check_landmarks(changed, digest)
                lines[-1] = b"M104 I1 S174 N0 C"
                with self.assertRaisesRegex(ValueError, "cooling drift"):
                    evidence.check_landmarks(lines, digest)

    # Q/O and Y-only G387 records follow the pinned H3C template. Coordinates
    # after the macro are deliberately synthetic, not guessed release travel.
    change = (
        b"M620 Q2",
        b"G1 Z3.2 F3000",
        b"T1",
        b"G387 Y295 J1 F60000",
        b"G387 Y265 J1 F18000",
        b"M620 O2",
    )
    extrusion = b"G1 X1 Y2 E.1"
    retract = b"G1 X130.6 Y135.548 E-.57"

    def test_localize_one_extra_waypoint_despite_equal_extrusions(self):
        start = [b"G387 Y265 J1 F18000", b"M620 O1", self.extrusion]
        common = [*start, self.retract, *self.change]
        end = [b"G1 X7 Y8", self.extrusion, b"T65535"]
        direct = trace([*common, *end])
        detour = trace([*common, b"G1 X6 Y9", *end])
        self.assertEqual(
            detour["tower"],
            [
                {
                    "change": 2,
                    "nextXYE": 2,
                    "priorXY": ["X130.6", "Y135.548"],
                    "macroXMoves": 0,
                    "G387": [["Y295"], ["Y265"]],
                    "approachXY": [["X6", "Y9"], ["X7", "Y8"]],
                }
            ],
        )
        self.assertEqual(direct["counts"]["approachXY"], 1)
        self.assertEqual(detour["counts"]["approachXY"], 2)
        self.assertEqual(direct["otherSha256"], detour["otherSha256"])
        rest = b"\n".join([*common, self.extrusion, b"T65535"])
        self.assertEqual(direct["otherSha256"], hashlib.sha256(rest).hexdigest())
        self.assertNotEqual(
            direct["otherSha256"], trace([*common, *end[:-1]])["otherSha256"]
        )

    def test_count_only_x_motion_inside_the_change_not_in_approach_or_setup(self):
        lines = [
            b"G1 X99",
            *self.change[:-1],
            b"M620 X1",
            b"G1 X12 Y13",
            b"G387 X14 J1 F60000",
            self.change[-1],
            b"G1 X15",
            self.extrusion,
        ]
        route = trace(lines)["tower"][0]
        self.assertEqual(route["macroXMoves"], 2)
        self.assertEqual(route["approachXY"], [["X15"]])

    def test_heater_placement_uses_extrusion_ordinal_not_progress_or_line_text(self):
        cooldown = b"M104 I0 S174 N0 C"
        lines = [self.extrusion, b"M400", cooldown, self.extrusion]
        after = trace([*lines, b"M104 I0 S220 N0 W"])
        shifted = trace([b"M73 P74 R2", *lines])
        moved = trace([self.extrusion, self.extrusion, cooldown, b"M400"])
        self.assertEqual(after["counts"]["injectedM104"], 2)
        self.assertEqual(shifted["counts"]["M73"], 1)
        self.assertEqual(shifted["counts"]["M400"], 1)
        self.assertEqual(
            shifted["temperatures"][0],
            {
                "command": 4,
                "afterXYE": 1,
                "filament": 0,
                "target": 174,
                "phase": "C",
                "wait": True,
            },
        )
        self.assertEqual(after["temperatures"][0]["command"], 3)
        self.assertEqual(after["temperatures"][1]["phase"], "W")
        self.assertEqual(moved["temperatures"][0]["afterXYE"], 2)
        self.assertFalse(moved["temperatures"][0]["wait"])
        for line in (b"M104 I0 S174", b"M104 I0 S174 N1 C", b"M104 S0"):
            self.assertEqual(trace([line])["counts"], {"other": 1})

    def test_unpaired_macro_or_missing_next_extrusion_is_not_a_route(self):
        with self.assertRaises(ValueError):
            trace([*self.change[:-1], b"M620 O3", self.extrusion])
        with self.assertRaisesRegex(ValueError, "Missing extrusion"):
            trace([*self.change, self.retract])


def reject(lines):
    commands = b"\n".join(lines)
    gcode = b"; Legal and Compliance Notice\n" + commands
    md5 = hashlib.md5(gcode, usedforsecurity=False).hexdigest().upper()
    archive = Mock()
    archive.read.side_effect = {
        evidence.GCODE: gcode,
        evidence.GCODE + ".md5": md5.encode(),
    }.__getitem__
    actual = hashlib.sha256(commands).hexdigest()
    stderr = io.StringIO()
    with redirect_stderr(stderr):
        try:
            evidence.check_commands(archive, gcode, evidence.COMMANDS["pair"], True)
        except ValueError as error:
            if str(error) != f"Unreviewed commands: {actual}":
                raise
        else:
            raise AssertionError("Accepted an unreviewed pair")
    return json.loads(stderr.getvalue().removeprefix("rejected H3C pair "))


class RejectedPair(unittest.TestCase):
    # Synthetic 1,230-line subset. Keep the real full-stream pin throughout.
    subset = "c60ed74e74d007490cec2eedfa1d365905004740edbce32ad35fcc2d2b269715"
    moves = (b"G1 X1 Y2 E.1",) * 1230

    def test_same_xy_does_not_turn_drift_into_a_result(self):
        lines = [
            *self.moves[:405],
            b"G1 X130.6 Y135.548 E-.57",
            b"M400",
            b"M104 I0 S173 N0 C",
        ]
        for change in range(2, 7):
            lines.extend(
                [f"M620 Q{change}".encode(), f"M620 O{change}".encode(), b"G1 X5"]
            )
            lines.append(self.moves[0])
        with patch.object(evidence, "PAIR_XY_E", self.subset):
            report = reject([*lines, *self.moves[410:]])
        self.assertTrue(report["sameXYE"])
        self.assertTrue(report["command406MatchesRelease"])
        self.assertEqual(report["expected"], evidence.COMMANDS["pair"])
        self.assertEqual(report["temperatures"][0]["afterXYE"], 405)
        self.assertEqual(report["tower"][0]["nextXYE"], 406)
        self.assertEqual(report["countDeltaFromSource"]["approachXY"], 5 - 19)
        self.assertFalse(report["sameOtherAsSource"])

    def test_do_not_align_to_changed_extrusions_or_echo_unreviewed_text(self):
        report = reject([b"M104 XPRIVATE", *self.moves])
        self.assertEqual(report["xySha256"], self.subset)
        self.assertFalse(report["sameXYE"])
        self.assertNotIn("tower", report)
        self.assertNotIn("PRIVATE", json.dumps(report))
        self.assertNotIn("xyCount", reject([b"G1 X1 Ebad"]))
        self.assertNotIn("xyCount", reject([b"G1 X1"] * 4097))

    def test_bad_routes_do_not_leak_or_replace_the_original_refusal(self):
        macros = [
            line
            for i in range(3, 7)
            for line in (f"M620 Q{i}".encode(), f"M620 O{i}".encode(), self.moves[0])
        ]
        with patch.object(evidence, "PAIR_XY_E", self.subset):
            for route in ([b"G1 XPRIVATE"], [b"G1 X2"] * 500, [b"G1 Y\xff"]):
                lines = [
                    b"M620 Q2",
                    b"M620 O2",
                    *route,
                    self.moves[0],
                    *macros,
                    *self.moves[5:],
                ]
                report = reject(lines)
                self.assertTrue(report["sameXYE"])
                self.assertNotIn("tower", report)
                self.assertNotIn("PRIVATE", json.dumps(report))
            broken = [b"M620 Q2", *macros, b"M620 O2", *self.moves[4:]]
            self.assertNotIn("tower", reject(broken))

    def test_arm_source_reference_is_not_the_translated_failure(self):
        # Only the source reached pair_trace in Actions job 163007674371.
        trace = {
            "counts": {
                "M73": 37,
                "M400": 80,
                "injectedM104": 10,
                "approachXY": 19,
                "other": 2624,
            },
            "otherSha256": "174894ba63bc30fa5aac20c065a53adafe04cb6955eb45989de46c79452be440",
        }
        delta = evidence.source_delta(trace)
        self.assertTrue(delta["sameOtherAsSource"])
        self.assertEqual(set(delta["countDeltaFromSource"].values()), {0})
        rejected = "12fb7a10314c0e6f76ae5d7c67eeb8803bd3c5d1fda1a1e80e2e6187c21ea3e5"
        self.assertNotIn(rejected, evidence.PAIR_LANDMARKS)
