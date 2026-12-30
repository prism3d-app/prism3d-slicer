"""Independent binary32 and negative trace controls for the U1 wipe experiment."""

import unittest

from tools.ci.orca_cli.wipe.width import check_trace, outer_wall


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
