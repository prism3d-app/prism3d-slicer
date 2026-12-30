"""Synthetic scheduled trace checks; the real release is opt-in."""

import io
import unittest
from contextlib import redirect_stderr
from importlib import import_module

check = import_module("engines.elegoo-slicer.factory.check")


def wall(left, right, inner=False):
    role = "Inner wall" if inner else "Outer wall"
    return (
        f"{role}\nG1 X{left} Y3 E.12\nG1 X{left} Y1 E.12\n"
        f"G1 X{right} Y1 E.12\nG1 X{right} Y2.96 E.12\n"
    )


def model(tool, z):
    skin = "Bottom surface" if z == "0.2" else "Top surface"
    paths = wall(tool, tool + 3) + f"{skin}\nG1 X2 Y4 E.04\n"
    if skin == "Top surface":
        paths += "G1 X3 Y4 F6000\nG1 X4 Y2 E.03\n"
    source = f"T{tool} Z{z}\n" + paths
    release = f"G1 X{tool + 3} Y3 Z.6\nG1 Z{z}\n;TYPE:" + paths.replace(
        skin, ";TYPE:" + skin
    )
    release += ";WIPE_START\nG1 X8 Y9 E-.1\n;WIPE_END\n"
    return source, release


def tower(tool):
    core = "; CP TOOLCHANGE START\n"
    if tool is not None:
        core += f"G1 Z3 F1200\nM6211 T{tool} L{tool + 1} Q210\nT{tool}\n"
    core += "G1  X64.750 Y174.750 F30000\n; CP TOOLCHANGE END\n"
    if tool is not None:
        core += ";TYPE:Prime tower\nG1  X30.250  E1.2922 F990\nG1  Y169.500  E0.0190\n"
    return (
        "Tower\n" + core + "End tower\n",
        "SET_CONDITION A=WIPE_TOWER\nG1 X1 Y2 Z3\n"
        + core.replace("G1  Y", "M73 P40 R8\nG1  Y")
        + "SET_CONDITION_END A=WIPE_TOWER\n",
    )


def sample(dual):
    segments = [("", "; EXECUTABLE_BLOCK_START\nT0\n")]
    for index, z in enumerate(("0.2", "0.4")):
        segments.append(("", f";Z:{z}\n"))
        segments.append(model(index if dual else 0, z))
        if dual:
            segments.extend([tower(1 - index), model(1 - index, z)])
    if dual:
        segments.append(tower(None))
    segments.append(("", "; EXECUTABLE_BLOCK_END\n"))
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
        wall(1, 2) + "G1 X1 Y3 F30000\nGap infill\n;WIDTH:0.480842\nG1 X1 Y7 E.24881\n"
    )
    change, block = tower(0)
    source = "T1 Z0.4\n" + paths + change + "T0 Z0.4\n" + rib
    block = block.replace("M6211", "M73 P16 R9\nM6211")
    layer = "G1 X11 Y3 Z.8 F30000\nG1 Z.4\n"
    paths = paths.replace("Outer wall", "G1 X12 Y3 F30000\nOuter wall")
    approach = "G1 X50 Y64 Z.8 F30000\nG1 X2 Y3 Z.8\nM73 P17 R9\nG1 Z.4\n"
    release = (
        f"; EXECUTABLE_BLOCK_START\nT1\n;Z:0.4\n{layer}{paths}{block}{approach}{rib}"
    )
    for role in ("Inner wall", "Outer wall", "Internal solid infill", "Gap infill"):
        release = release.replace(role, ";TYPE:" + role)
    wipe = ";WIPE_START\nG1 X4 Y4 E-.05\n;WIPE_END\n"
    release = release.replace("G1 X3 Y4 Z.8", wipe + "G1 X3 Y4 Z.8")
    return source, (release + "; EXECUTABLE_BLOCK_END\n").encode()


class ScheduledPaths(unittest.TestCase):
    def test_wall_arrivals_use_the_source_corner_not_the_clipped_endpoint(self):
        source, data = mixed_plate()
        with redirect_stderr(io.StringIO()) as log:
            check.compare_paths("ECC2", "rib", source, data)
        self.assertIn("wall arrival XY: 1 layer, 1 tower, 1 wall", log.getvalue())
        for old, new in (
            (b"X11 Y3 Z.8", b"X11 Y2.96 Z.8"),
            (b"X12 Y3 F30000", b"X12.0 Y3 F30000"),
            (b"X2 Y3 Z.8", b"X12 Y3 Z.8"),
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
            (b"G1 X1 Y3 F30000", b"G1 X1 Y3 F30001"),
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
            (b"M6211 T1 L2 Q210\n", b""),
            (b"T1\n", b"T0\n"),
            (b"G1  X64.750 Y174.750 F30000\n", b""),
            (b"G1  Y169.500", b"G2  Y169.500"),
            (b"SET_CONDITION_END A=WIPE_TOWER\n", b""),
            (b"; EXECUTABLE_BLOCK_END", b""),
        ):
            with self.subTest(old=old), self.assertRaises(ValueError):
                check.compare_paths("ECC2", "cool", source, data.replace(old, new, 1))
