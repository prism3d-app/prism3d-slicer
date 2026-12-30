"""Synthetic scheduled trace checks; the real release is opt-in."""

import io
import unittest
from contextlib import redirect_stderr
from importlib import import_module

check = import_module("engines.elegoo-slicer.factory.check")


def model(tool, z):
    skin = "Bottom surface" if z == "0.2" else "Top surface"
    paths = f"Outer wall\nG1 X{tool} Y3 E.12\n{skin}\nG1 X2 Y4 E.04\n"
    if skin == "Top surface":
        paths += "G1 X3 Y4 F6000\nG1 X4 Y2 E.03\n"
    source = f"T{tool} Z{z}\n" + paths
    release = paths.replace("Outer wall", ";TYPE:Outer wall").replace(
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


class ScheduledPaths(unittest.TestCase):
    def test_one_tool_and_alternating_tools_keep_plate_order(self):
        for name, dual in (("ECC", False), ("ECC2", True)):
            source, data = sample(dual)
            with redirect_stderr(io.StringIO()) as log:
                check.compare_paths(name, "cool", source, data)
            self.assertIn("NO-GO", log.getvalue())
            self.assertIn(f"{3 if dual else 0} tower blocks", log.getvalue())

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
