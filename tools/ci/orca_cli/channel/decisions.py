"""Predict the two rounding boundaries for the pinned U1 channels only."""

import math
from fractions import Fraction

from tools.ci.orca_cli.wipe.width import binary32

# Join counts in length, forward contour and reverse contour order. The
# final pass uses a different boundary from the first seven passes.
SCORES = {
    ("south", False): ((9, 10, 10), (10, 10, 9)),
    ("south", True): ((10, 10, 10), (10, 10, 9)),
    ("west", False): ((8, 10, 10), (10, 10, 10)),
    ("west", True): ((9, 10, 10), (9, 10, 10)),
}


def grid(contracted: bool) -> tuple[float, float, int]:
    # These binary32 inputs have an exact product and difference in binary64.
    correction = binary32(0.2) * binary32(1 - math.pi / 4)
    spacing = binary32(0.45) - (correction if contracted else binary32(correction))
    spacing = binary32(spacing)
    density = binary32(0.15)
    # FillCrossHatch truncates twice, not just at the end.
    pitch = int(spacing / 1e-6 / density)
    return spacing, density, int(pitch * 1.08)


def check_grid(lines: list[str], name: str, contracted: bool) -> None:
    # Bridge anchoring on layer 10 precedes the seven actual fill passes.
    layers = (10, *range(4, 11))
    rows = [line for line in lines if line.startswith(("grid ", "joins "))]
    if len(rows) != 4 * len(layers):
        raise ValueError("unexpected crosshatch pass count")
    early, last = SCORES[name, contracted]
    expected = grid(contracted)
    for i, layer in enumerate(layers):
        label, spacing, density, pitch = rows[4 * i].rsplit(" ", 3)
        actual = float.fromhex(spacing), float.fromhex(density), int(pitch)
        if label != f"grid {layer}" or actual != expected:
            raise ValueError("unexpected crosshatch grid")
        scores = last if i == len(layers) - 1 else early
        if rows[4 * i + 1 : 4 * i + 4] != [f"joins {n}" for n in scores]:
            raise ValueError("unexpected connection scores")


def west_hit(contracted: bool) -> tuple[float, float]:
    # The diagonal intersects the vertical edge at the exact Y below.
    # Clipper first rounds t to binary64, even in the contracted case.
    start, end = 9233985, -9233985
    y = -7149149 + (start - 9312095)
    t = (y - start) / (end - start)
    if contracted:
        return t, float(start + Fraction(t) * (end - start))
    return t, start + t * (end - start)


def check_west(lines: list[str], contracted: bool) -> None:
    edge = "hit 9233985 9233985 9233985 -9233985 9312095 -7149149 7149149 -9312095"
    t, y = west_hit(contracted)
    hit = f"{edge} {t.hex()} 9233985 {int(y)}"

    # FillConcentricInternal rotates the loop to the nearest point to (0,0).
    # Point::nearest_point_index replaces the incumbent on equal distances.
    triangle = (
        "0 8984385,-7743478 8984385,-8984385 7743480,-8984385"
        if contracted
        else "2 8984385,-7743479 8984385,-8984385 7743479,-8984385"
    )
    rows = [line for line in lines if line.startswith((edge, "loop 3 ", "loop 13 "))]
    if rows != [hit, f"loop 3 {triangle}", hit, f"loop 13 {triangle}"]:
        raise ValueError("unexpected west intersection, triangle or starting vertex")
