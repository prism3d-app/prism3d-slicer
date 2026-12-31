"""Independent binary32 and negative trace controls for the U1 wipe experiment."""

import math
import subprocess
import unittest
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

from tools.ci.orca_cli.channel.decisions import grid, west_hit
from tools.ci.orca_cli.wipe.width import binary32, check_trace, outer_wall


class ContractionProbe(unittest.TestCase):
    def test_native_separate_and_explicit_fused_controls(self):
        # Do not require Clang or an FMA instruction from the host compiler.
        # The optional target-specific disassembly is in wipe/contraction.md.
        source = Path("tools/ci/orca_cli/wipe")
        with TemporaryDirectory() as tmp:
            probe = Path(tmp) / "probe"
            subprocess.run(
                [
                    "c++", "-std=c++17", "-O2", "-ffp-contract=off", "-fno-lto",
                    source / "contraction.cpp", source / "contraction_main.cpp", "-o", probe,
                ],
                check=True,
            )
            rows = subprocess.check_output([probe], text=True).splitlines()
        for contracted, row in zip((False, True), rows, strict=True):
            _, (width, area, _, feed) = outer_wall(contracted)
            self.assertEqual(
                tuple(map(float.fromhex, row.split())),
                (width, area, feed, grid(contracted)[0], west_hit(contracted)[1]),
            )

    def test_fusing_only_the_area_subtraction_preserves_both_box_results(self):
        # Force just the inner double multiply-subtract to round once.
        # The outer product still narrows to binary32 at the return.
        corner = Fraction(1 - math.pi / 4)
        for contracted in (False, True):
            (_, _, height, width), (_, area, _, _) = outer_wall(contracted)
            inner = float(Fraction(width) - Fraction(height) * corner)
            self.assertEqual(binary32(height * inner), area)


class WipeTrace(unittest.TestCase):
    def test_one_width_bit_crosses_the_formatter_boundary(self):
        separate, wall = outer_wall(False)
        contracted, fused_wall = outer_wall(True)
        self.assertEqual(separate[:3], contracted[:3])
        self.assertEqual(separate[3], float.fromhex("0x1.ae145p-2"))
        self.assertEqual(contracted[3], float.fromhex("0x1.ae1452p-2"))
        self.assertEqual(wall[-1], float.fromhex("0x1.306f46bdae2d6p+13"))
        self.assertEqual(fused_wall[-1], float.fromhex("0x1.306f44c51635dp+13"))
        self.assertEqual(round(wall[-1] * 1000), 9741910)
        self.assertEqual(round(fused_wall[-1] * 1000), 9741909)

    def test_exact_trace_including_wall_to_wipe_handoff(self):
        edge = "width 0x1.703dcp+18 0x1.8221p-2 0x1.99999ap-3 0x1.ae1452p-2\n"
        wall = "wall 0x1.ae1452p-2 0x1.34e734p-4 0x1.2eb99e7ae147bp-4 0x1.306f44c51635dp+13\n"
        wipe = "wipe 0x1.306f44c51635dp+13\n"
        trace = edge * 60 + (wall + wipe + wipe) * 15
        check_trace(trace, contracted=True)
        with self.assertRaises(ValueError):
            check_trace(trace, contracted=False)
        for corrupted in (
            trace.replace("1.8221p", "1.8222p"),
            trace.replace("1.34e734p", "1.34e732p"),
            trace.replace(wipe, "wipe 0x1.306f44c51635ep+13\n"),
            trace.removesuffix(wipe),
            trace + "warning\n",
        ):
            with self.assertRaises(ValueError):
                check_trace(corrupted, contracted=True)
