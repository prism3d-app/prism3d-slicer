"""Synthetic scheduled trace checks; the real release is opt-in."""

import io
import json
import unittest
from contextlib import redirect_stderr
from decimal import Decimal
from importlib import import_module
from pathlib import Path

check = import_module("engines.elegoo-slicer.factory.check")

# Synthetic due-east travel from (133, 128) to (139, 128).
LIFT = """G1 X133.951 Y128.458 Z0.457143
G1 X134.186 Y129.488 Z0.514286
G1 X133.528 Y130.313 Z0.571429
G1 X132.472 Y130.313 Z0.628571
G1 X131.814 Y129.488 Z0.685714
G1 X132.049 Y128.458 Z0.742857
G1 X133 Y128 Z0.8
G1 X139 Y128 Z.8
"""

# Only the eight lines reported by replay 52749999686, job 163264313252.
OBSERVED = """G1 X134.075 Y129.221 Z0.457143
G1 X134.088 Y130.277 Z0.514286
G1 X133.271 Y130.945 Z0.571429
G1 X132.238 Y130.723 Z0.628571
G1 X131.768 Y129.777 Z0.685714
G1 X132.215 Y128.82 Z0.742857
G1 X133.241 Y128.573 Z0.8
G1 X139.398 Y129.898 Z.8
"""


def wall(left, right, inner=False):
    role = "Inner wall" if inner else "Outer wall"
    return (
        f"{role}\nG1 X{left} Y3 E.12\nG1 X{left} Y1 E.12\n"
        f"G1 X{right} Y1 E.12\nG1 X{right} Y2.96 E.12\n"
    )


def wall_exit(wipe, travel, z):
    return (
        "G1 E-.728 F1800\n;WIPE_START\nG1 F30000\n"
        f"G1 {wipe} E-.072\n;WIPE_END\n{travel}\n"
        f"G1 Z{z.removeprefix('0')}\nG1 E.8 F1800\n"
    )


def model(tool, z):
    skin = "Bottom surface" if z == "0.2" else "Top surface"
    loop = wall(tool, tool + 3)
    entry = f"G1 X{tool + 3} Y3 Z.6\n"
    wipe = f"X{tool + 1}.8 Y2.976"
    if tool == 1 and z == "0.4":
        loop = wall(135, 139).replace(" Y3 ", " Y128 ").replace("Y2.96", "Y127.96")
        wipe = "X137.8 Y127.972"
        entry = ";WIPE_START\nG1 X133 Y128 E-.1\n;WIPE_END\n" + LIFT
    travel = "G1 X2 Y4 Z" + (".6" if z == "0.2" else ".8")
    paths = loop + f"{travel}\n{skin}\nG1 X2 Y4 E.04\n"
    if skin == "Top surface":
        paths += "G1 X3 Y4 F6000\nG1 X4 Y2 E.03\n"
    source = f"T{tool} Z{z}\n" + paths
    release = (
        entry
        + f"G1 Z{z.removeprefix('0')}\n;TYPE:"
        + paths.replace(travel + "\n", wall_exit(wipe, travel, z)).replace(
            skin, ";TYPE:" + skin
        )
    )
    release += ";WIPE_START\nG1 F30000\nG1 X8 Y9 E-.1\n;WIPE_END\n"
    return source, release


def startup(first, total, dual):
    commands = (
        "; EXECUTABLE_BLOCK_START\n;TYPE:Custom\nG90\nM83\n"
        f"M6211 A1 L200 T{first} Q210 R210 S210\nT{first}\n"
        "G1 X127 Y-1.2 F20000\nG1 F6000\nG1 X82 E.8\n"
        f"SET_PRINT_STATS_INFO TOTAL_LAYER={total} CURRENT_LAYER=0\n"
    )
    if dual:
        commands += f"M6211 T{first} L0 M523 N523 Q210 R240 S210\nT{first}\n"
    return commands


def tower(tool, z=None):
    core = "; CP TOOLCHANGE START\n"
    if tool is not None:
        core += f"G1 Z3 F1200\nM6211 T{tool} L{tool + 1} M523 N523 Q210 R240 S210\nT{tool}\n"
    core += "G1  X64.750 Y174.750 F30000\n; CP TOOLCHANGE END\n"
    if tool is not None:
        core += ";TYPE:Prime tower\nG1  X30.250  E1.2922 F990\nG1  Y169.500  E0.0190\n"
    release = core.replace("G1  Y", "M73 P40 R8\nG1  Y")
    if tool is not None:
        release = release.replace(
            ";TYPE:Prime", f"G1 Z{z.removeprefix('0')} F30000\n;TYPE:Prime"
        )
    return (
        "Tower\n" + core + "End tower\n",
        "SET_CONDITION A=WIPE_TOWER\nG1 X1 Y2 Z3\n"
        + release
        + "SET_CONDITION_END A=WIPE_TOWER\n",
    )


def sample(dual):
    segments = [("", startup(0, 2, dual))]
    for index, z in enumerate(("0.2", "0.4")):
        events = (
            f";Z:{z}\nSET_PRINT_STATS_INFO TOTAL_LAYER=2 CURRENT_LAYER={index + 1}\n"
        )
        segments.append(("", events))
        segments.append(model(index if dual else 0, z))
        if dual:
            segments.extend([tower(1 - index, z), model(1 - index, z)])
    if dual:
        segments.append(tower(None))
    segments.append(("", ";TYPE:Custom\nG2 I1 J0 Z1.5 F3000\n; EXECUTABLE_BLOCK_END\n"))
    source, release = map("".join, zip(*segments, strict=True))
    return source, release.encode()


def mixed_plate():
    """The larger white box prints first; black has just a wall and gap."""
    paths = wall(9, 11, inner=True) + wall(8, 12)
    paths += (
        "G1 X7 Y7 Z.8\n"
        "Internal solid infill\n;WIDTH:0.419999\nG1 X5 Y4 E.04\n"
        "G1 X3 Y4 Z.8\n;WIDTH:0.442592\nG1 X2 Y2 E.00273\n"
    )
    rib = (
        wall(1, 2)
        + "G1 X1.5 Y3 F30000\nGap infill\n;WIDTH:0.480842\nG1 X1 Y7 E.24881\n"
    )
    change, block = tower(0, "0.4")
    source = "T1 Z0.4\n" + paths + change + "T0 Z0.4\n" + rib
    block = block.replace("M6211", "M73 P16 R9\nM6211")
    layer = "G1 X11 Y3 Z.8 F30000\nG1 Z.4\n"
    paths = paths.replace("Outer wall", "G1 X12 Y3 F30000\nOuter wall")
    paths = paths.replace(
        "G1 X7 Y7 Z.8\n", wall_exit("X10.8 Y2.972", "G1 X7 Y7 Z.8", "0.4")
    )
    paths = paths.replace("G1 X3 Y4 Z.8\n", "G1 X3 Y4 Z.8\nG1 Z.4\n")
    approach = "G1 X50 Y64 Z.8 F30000\nG1 X2 Y3 Z.8\nM73 P17 R9\nG1 Z.4\n"
    release = (
        startup(1, 1, True)
        + ";Z:0.4\nSET_PRINT_STATS_INFO TOTAL_LAYER=1 CURRENT_LAYER=1\n"
        + f"{layer}{paths}{block}{approach}{rib}"
    )
    for role in ("Inner wall", "Outer wall", "Internal solid infill", "Gap infill"):
        release = release.replace(role, ";TYPE:" + role)
    wipe = ";WIPE_START\nG1 X4 Y4 E-.05\n;WIPE_END\n"
    release = release.replace("G1 X3 Y4 Z.8", wipe + "G1 X3 Y4 Z.8")
    return source, (release + ";TYPE:Custom\n; EXECUTABLE_BLOCK_END\n").encode()


class ScheduledPaths(unittest.TestCase):
    def test_outer_wipe_reconstructs_both_pinned_first_wipes(self):
        root = Path(check.__file__).parents[1]
        # First-layer box: 0.10 mm elephant foot, half 0.50 mm width,
        # and a 0.04 mm seam clip. Carbon 2 subtracts 1.5 from Y.
        for target, left, top in (("ECC", 124, 132), ("ECC2", 116, 130.5)):
            report = json.loads((root / f"{target}.json").read_bytes())
            wall = [
                f"G1 X{left + 0.35} Y{top - 0.35} E.12",
                f"G1 X{left + 7.65} Y{top - 0.39} E.12",
            ]
            predicted = check.departure.transition(
                wall, "G1 X120 Y124 Z.6", Decimal("0.2"), "F1800"
            )
            self.assertEqual(predicted[2:4], report["gcode"]["first_wipe"])
            self.assertEqual(predicted[0], "G1 E-.728")

    def test_complete_box_departure_and_short_rib_control(self):
        source, data = mixed_plate()
        with redirect_stderr(io.StringIO()) as log:
            check.compare_paths("ECC2", "rib", source, data)
        self.assertIn("outer wall to fill: 1 wipe/hop, 1 direct", log.getvalue())
        for old, new in (
            (b"E-.728", b"E-.729"),
            (b"E-.072", b"E-.0720"),
            (b"X10.8 Y2.972", b"X10.8 Y2.96"),
            (b"X10.8 Y2.972", b"X10.8 Y3"),
            (b"G1 F30000", b"G1 F29999"),
            (b"G1 E.8 F1800", b"G1 E.79 F1800"),
            (b"G1 E.8 F1800", b"G1 Z.4\nG1 E.8 F1800"),
            (b"G1 E-.728 F1800", b"G1 E-.728"),
            (b"G1 X1.5 Y3", b"G1 E-.728 F1800\nG1 X1.5 Y3"),
        ):
            with (
                self.subTest(old=old),
                self.assertRaisesRegex(ValueError, "wall to fill"),
            ):
                check.compare_paths("ECC2", "rib", source, data.replace(old, new, 1))

    def test_retract_feed_is_omitted_only_when_already_active(self):
        source, data = sample(False)
        for replacement in (
            b"G1 F1800\n;TYPE:Outer wall\n",
            b";TYPE:Outer wall\nG1 F1800\n",
        ):
            changed = data.replace(b";TYPE:Outer wall\n", replacement, 1)
            with self.assertRaisesRegex(ValueError, "wall to fill"):
                check.compare_paths("ECC", "cool", source, changed)
            changed = changed.replace(b"G1 E-.728 F1800", b"G1 E-.728", 1)
            with redirect_stderr(io.StringIO()):
                check.compare_paths("ECC", "cool", source, changed)

    def test_source_and_release_cannot_share_the_wrong_hop(self):
        source, data = mixed_plate()
        with self.assertRaisesRegex(ValueError, "wall to fill"):
            check.compare_paths(
                "ECC2",
                "rib",
                source.replace("X7 Y7 Z.8", "X7 Y7 Z.9"),
                data.replace(b"X7 Y7 Z.8", b"X7 Y7 Z.9"),
            )

    def test_travel_threshold_is_measured_from_the_clip_before_wiping(self):
        loop = wall(8, 12).splitlines()[1:]
        at_limit = check.departure.transition(
            loop, "G1 X11.2 Y2.96 Z1", Decimal("0.6"), None
        )
        self.assertEqual(at_limit[5:7], ["G1 X11.2 Y2.96 Z1", "G1 Z.6"])
        shorter = check.departure.transition(
            loop, "G1 X11.201 Y2.96 F30000", Decimal("0.6"), None
        )
        self.assertEqual(shorter, ["G1 X11.201 Y2.96 F30000"])
        with self.assertRaisesRegex(ValueError, "single-segment"):
            check.departure.transition(
                wall(11, 12).splitlines()[1:], "G1 X1 Y1 Z1", Decimal("0.6"), None
            )

    def test_observed_ecc2_approach_and_exact_rejections(self):
        # The preceding wipe wasn't in the log. Supply the closure as its
        # synthetic endpoint, independently tested in the plate case below.
        anchor = "G1 X133.241 Y128.573 E-.1"
        check.spiral.check(OBSERVED.splitlines(), "0.4", anchor, OBSERVED)
        for old, new in (
            ("134.075", "134.076"),
            ("130.277", "130.28"),
            ("129.777", "129.7770"),
            ("Z0.514286", "Z0.514287"),
            ("Z0.8", "Z.8"),
            ("Z.8", "Z.9"),
            ("X139.398", "X134.398"),
            ("Y129.221", "Y129.221 E.01"),
            ("G1 X132.215", "G2 X132.215"),
        ):
            changed = OBSERVED.replace(old, new, 1)
            with self.subTest(old=old), self.assertRaises(ValueError):
                check.spiral.check(changed.splitlines(), "0.4", anchor, changed)

    def test_layer_spiral_is_required_and_bound_to_wipe_and_seam(self):
        source, data = sample(True)
        leg = b"G1 X139 Y128 Z.8\n"
        for old, new in (
            (LIFT.encode(), leg),
            (b"G1 X133 Y128 E-.1", b"G1 X132 Y128 E-.1"),
            (leg, b"G1 X139.001 Y128 Z.8\n"),
            (leg, b"G1 Z.7\n" + leg),
            (leg, leg * 2),
            (b"G1 X132.049", b"G1 X131.049"),
        ):
            with self.subTest(old=old), self.assertRaises(ValueError):
                check.compare_paths("ECC2", "cool", source, data.replace(old, new, 1))
        with self.assertRaisesRegex(ValueError, "direct or sloped"):
            check.approach(LIFT.splitlines(), "tower")
        changed = data.replace(leg, b"M73 P30 R1\n" + leg)
        with redirect_stderr(io.StringIO()) as log:
            check.compare_paths("ECC2", "cool", source, changed)
        self.assertIn("1 segmented layer lifts", log.getvalue())

    def test_lift_to_whole_and_above_one_mm(self):
        for layer, top in (("0.6", "1"), ("0.8", "1.2"), ("1", "1.4")):
            moves = LIFT.splitlines()
            for i in range(7):
                height = float(layer) + (i + 1) * 0.4 / 7
                moves[i] = moves[i].split(" Z")[0] + f" Z{height:g}"
            moves[-1] = f"G1 X139 Y128 Z{top}"
            check.spiral.check(moves, layer, "G1 X133 Y128", "\n".join(moves))

    def test_mismatch_diagnostics_identify_first_difference_and_bound_output(self):
        source, data = sample(True)
        for old, label in (
            (b"G1 X133.951", "T1 Z0.4 layer"),
            (b"G1 X135 Y128", "scheduled paths differ at"),
            (b"CURRENT_LAYER=0", "print schedule at"),
        ):
            with (
                self.subTest(label=label),
                self.assertRaisesRegex(ValueError, label) as failure,
            ):
                check.compare_paths(
                    "ECC2", "cool", source, data.replace(old, old + b"9" * 2000)
                )
            self.assertLess(len(str(failure.exception)), 1200)

    def test_initial_load_and_diagonal_reselection_follow_the_first_model(self):
        source, data = mixed_plate()
        for old, new in (
            (b"L200 T1", b"L200 T0"),
            (b"S210\nT1", b"S210\nT0"),
            (b"L0 M523", b"L0.0 M523"),
            (b"M523", b"M524"),
            (b"M6211 T1 L0 M523 N523 Q210 R240 S210\nT1\n", b""),
            (b"CURRENT_LAYER=0", b"CURRENT_LAYER=0\nT1"),
            (b"TOTAL_LAYER=1", b"TOTAL_LAYER=2"),
            (b"CURRENT_LAYER=1", b"CURRENT_LAYER=0"),
        ):
            with self.subTest(old=old), self.assertRaisesRegex(ValueError, "schedule"):
                check.compare_paths("ECC2", "rib", source, data.replace(old, new, 1))

    def test_both_printers_reject_missing_or_misplaced_layer_updates(self):
        for name, dual in (("ECC", False), ("ECC2", True)):
            source, data = sample(dual)
            update = b"SET_PRINT_STATS_INFO TOTAL_LAYER=2 CURRENT_LAYER=2\n"
            for changed in (
                data.replace(update, b""),
                data.replace(update, update * 2),
                data.replace(b";Z:0.4\n" + update, update + b";Z:0.4\n"),
            ):
                with (
                    self.subTest(name=name),
                    self.assertRaisesRegex(ValueError, "schedule"),
                ):
                    check.compare_paths(name, "cool", source, changed)

    def test_modal_height_checks_and_release_motion_inventory(self):
        source, data = sample(True)
        data = data.replace(b"G1 X3 Y3 Z.6", b"G3 Z.6 I1 J0 P1 F30000\nG1 X3 Y3 Z.6")
        with redirect_stderr(io.StringIO()) as log:
            check.compare_paths("ECC2", "cool", source, data)
        for detail in (
            "start.extrusion=1",
            "model.arc-lift=2",
            "model.wipe=9",
            "model.extrusion=22",
            "model.travel-xy=2",
            "model.travel-xyz=15",
            "tower.extrusion=4",
            "end.arc-lift=1",
        ):
            self.assertIn(detail, log.getvalue())
        for old, new in (
            (b"G1 Z.2\n", b""),
            (b"G1 Z.2\n", b"G1 Z0.2\n"),
            (b"G1 Z.2 F30000", b"G1 Z.3 F30000"),
            (b"G1 Z.2\n", b"G1 Z.2\nG92 Z1\n"),
            (b"M83", b"M82"),
            (b"G90", b"G91"),
            (b"G1 X127", b"G0 X127"),
            (b"G1 X127", b"G1 X127 X126"),
            (b"G3 Z.6", b"G3 E.1 Z.6"),
            (b"E-.1", b"E.1"),
        ):
            with self.subTest(old=old), self.assertRaises(ValueError):
                check.compare_paths("ECC2", "cool", source, data.replace(old, new, 1))

    def test_tower_approach_cannot_hide_an_extra_extrusion(self):
        source, data = sample(True)
        extra = data.replace(b"G1 X1 Y2 Z3", b"G1 X1 Y2 E.01", 1)
        with self.assertRaisesRegex(ValueError, "plate extrusion"):
            check.compare_paths("ECC2", "cool", source, extra)

    def test_integer_top_layer_keeps_its_z(self):
        source, data = sample(False)
        source = source.replace("Z0.4", "Z1").replace("Z.8", "Z1.4")
        data = data.replace(b";Z:0.4", b";Z:1").replace(b"G1 Z.4", b"G1 Z1")
        data = data.replace(b"Z.8", b"Z1.4")
        with redirect_stderr(io.StringIO()):
            check.compare_paths("ECC", "cool", source, data)
        with self.assertRaisesRegex(ValueError, "expected Z1"):
            check.compare_paths(
                "ECC", "cool", source, data.replace(b"G1 Z1", b"G1 Z.1")
            )

    def test_wall_arrivals_use_the_source_corner_not_the_clipped_endpoint(self):
        source, data = mixed_plate()
        with redirect_stderr(io.StringIO()) as log:
            check.compare_paths("ECC2", "rib", source, data)
        self.assertIn("wall arrival XY: 1 layer, 1 tower, 1 wall", log.getvalue())
        for old, new in (
            (b"X11 Y3 Z.8", b"X11 Y2.96 Z.8"),
            (b"X12 Y3 F30000", b"X12.0 Y3 F30000"),
            (b"X2 Y3 Z.8", b"X12 Y3 Z.8"),
            (b"X50 Y64 Z.8", b"X50 Y64 Z.9"),
            (b"X50 Y64 Z.8", b"X50 Y64 E.2"),
            (b"G1 X50", b"G1 X9 Y8 Z.8\nG1 X50"),
            (b"G1 X12 Y3 F30000", b"G1 X12 Y3 Z0.4 F30000"),
            (b"G1 X2 Y3 Z.8\n", b""),
            (b"G1 X2 Y3 Z.8", b"G2 X2 Y3 Z.8"),
            (b"G1 X2 Y3 Z.8", b";WIPE_START\nG1 X2 Y3 Z.8\n;WIPE_END"),
            (b"G1 X11 Y3 Z.8", b"G1 X11 Y3 E-.072"),
            (b"G1 X12 Y3 F30000\n", b""),
            (b"G1 X12 Y3 F30000", b"G1 X8 Y8\nG1 X12 Y3 F30000"),
        ):
            with self.subTest(old=old), self.assertRaises(ValueError):
                check.compare_paths("ECC2", "rib", source, data.replace(old, new, 1))

    def test_reject_shared_nonrectangular_and_unclipped_loops(self):
        source, data = mixed_plate()
        for old, new in (("X9 Y1", "X10 Y1"), ("Y2.96", "Y3"), ("Y2.96", "Y.5")):
            with self.subTest(new=new), self.assertRaises(ValueError):
                check.compare_paths(
                    "ECC2",
                    "rib",
                    source.replace(old, new),
                    data.replace(old.encode(), new.encode()),
                )

    def test_plate_order_and_fill_widths_across_a_wipe(self):
        source, data = mixed_plate()
        with redirect_stderr(io.StringIO()) as log:
            check.compare_paths("ECC2", "rib", source, data)
        self.assertIn("1 interior and 1 gap", log.getvalue())
        for old, new in (
            (b"T1\n;Z:", b"T0\n;Z:"),
            (b"G1 X7 Y7 Z.8", b"G1 X7 Y7 Z.9"),
            (b"Internal solid infill", b"Bottom surface"),
            (b"G1 X5 Y4 E.04\n", b""),
            (b"G1 X3 Y4 Z.8\n", b""),
            (b"0.442592", b"0.44259"),
            (b"E.00273", b"E.002730"),
            (b"Gap infill", b"Internal solid infill"),
            (b"G1 X1.5 Y3 F30000", b"G1 X1.5 Y3 F30001"),
            (b"0.480842", b"0.480843"),
            (b"G1 X1 Y7 E.24881\n", b""),
            (b";WIPE_START\n", b""),
            (b";WIPE_END\n", b""),
            (b"M73 P16 R9", b"G1 Z9"),
        ):
            with self.subTest(old=old), self.assertRaises(ValueError):
                check.compare_paths("ECC2", "rib", source, data.replace(old, new, 1))

    def test_one_tool_and_alternating_tools_keep_plate_order(self):
        for name, dual in (("ECC", False), ("ECC2", True)):
            source, data = sample(dual)
            with redirect_stderr(io.StringIO()) as log:
                check.compare_paths(name, "cool", source, data)
            self.assertIn("NO-GO", log.getvalue())
            self.assertIn(f"{3 if dual else 0} tower blocks", log.getvalue())
            self.assertIn(f"2 layer, {2 if dual else 0} tower, 0 wall", log.getvalue())

    def test_fail_on_changed_source_schedule_skin_macro_or_tower(self):
        source, data = sample(True)
        for old, new in (
            ("T1 Z0.4", "T0 Z0.4"),
            ("Bottom surface", "Top surface"),
            ("Y4 E.04", "Y4 E.040"),
            ("G1 X3 Y4 F6000\n", ""),
            ("G1 Z3", "G1 Z4"),
            ("T1 L2", "T1 L1"),
            ("Q210", "Q215"),
            ("E1.2922", "E1.2923"),
            ("Y169.500", "X169.500"),
            ("F990", "F999"),
            ("End tower\n", ""),
        ):
            with self.subTest(old=old), self.assertRaises(ValueError):
                check.compare_paths("ECC2", "cool", source.replace(old, new, 1), data)
        with self.assertRaises(ValueError):
            check.compare_paths(
                "ECC2", "cool", source.removesuffix(tower(None)[0]), data
            )

    def test_reject_unaccounted_changes_and_truncated_release(self):
        source, data = sample(True)
        for old, new in (
            (b";Z:0.2", b";Z:0.2\nT1"),
            (b";TYPE:Bottom surface", b";TYPE:Bridge"),
            (b"G1 Z3 F1200\n", b""),
            (b"M6211 T1 L2 M523 N523 Q210 R240 S210\n", b""),
            (b"T1\n", b"T0\n"),
            (b"G1  X64.750 Y174.750 F30000\n", b""),
            (b"G1  Y169.500", b"G2  Y169.500"),
            (b"SET_CONDITION_END A=WIPE_TOWER\n", b""),
            (b"; EXECUTABLE_BLOCK_END", b""),
        ):
            with self.subTest(old=old), self.assertRaises(ValueError):
                check.compare_paths("ECC2", "cool", source, data.replace(old, new, 1))
