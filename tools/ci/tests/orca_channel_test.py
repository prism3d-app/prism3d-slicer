"""Exact arithmetic and negative trace controls for the channel experiment."""

import math
import unittest

from tools.ci.orca_cli.channel.decisions import check_grid, check_west, grid, west_hit


class ChannelDecisions(unittest.TestCase):
    def test_spacing_crosses_the_first_integer_cut(self):
        before, density, pitch = grid(False)
        after, same_density, new_pitch = grid(True)
        self.assertEqual(before, float.fromhex("0x1.a0d97cp-2"))
        self.assertEqual(after, float.fromhex("0x1.a0d97ap-2"))
        self.assertEqual(same_density, density)
        self.assertEqual(int(before / 1e-6 / density), 2713864)
        self.assertEqual(int(after / 1e-6 / density), 2713863)
        self.assertEqual((pitch, new_pitch), (2930973, 2930972))

    def test_grid_and_scores_must_agree_on_each_pass(self):
        rows = []
        for layer in (10, *range(4, 11)):
            rows.append(f"grid {layer} 0x1.a0d97ap-2 0x1.333334p-3 2930972")
            rows.extend(["joins 10"] * 3)
        rows[-1] = "joins 9"
        check_grid(rows, "south", True)
        for bad in (
            rows[:-1],
            rows + rows,
            rows[4:] + rows[:4],
            rows[:-1] + ["joins 10"],
        ):
            with self.assertRaises(ValueError):
                check_grid(bad, "south", True)
        with self.assertRaises(ValueError):
            check_grid(rows, "west", True)

    def test_clipping_crosses_zero_directed_truncation(self):
        t, before = west_hit(False)
        same_t, after = west_hit(True)
        self.assertEqual(t, same_t)
        self.assertEqual(before, -7227259.0)
        self.assertEqual(after, math.nextafter(before, 0.0))
        self.assertEqual(int(after), -7227258)

    def test_west_requires_both_intersections_and_both_rotations(self):
        hit = (
            "hit 9233985 9233985 9233985 -9233985 9312095 -7149149 7149149 -9312095 "
            "0x1.c85dbdff152e1p-1 9233985 -7227258"
        )
        triangle = "0 8984385,-7743478 8984385,-8984385 7743480,-8984385"
        rows = [hit, f"loop 3 {triangle}", hit, f"loop 13 {triangle}"]
        check_west(rows, True)
        for bad in (
            rows[1:],
            rows[:-1],
            [hit, hit, rows[1], rows[3]],
            [hit.replace("7227258", "7227259"), *rows[1:]],
            [*rows[:3], rows[3].replace("13 0", "13 2")],
        ):
            with self.assertRaises(ValueError):
                check_west(bad, True)
