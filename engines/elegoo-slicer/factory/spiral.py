"""Carbon 2's non-arc layer lift, not general G-code arc recognition."""

import heapq
import math
import re
from decimal import Decimal
from itertools import product

# GCodeWriter::_spiral_travel_to_z, pinned 0.012 mm resolution and 3° slope.
SEGMENTS = round(8 * (0.01 / 0.012))
HOP = 0.4
RADIUS = HOP / (math.tau * math.atan(math.radians(3)))
GRID = 1_000_000  # libslic3r internal units per mm
XYZ = re.compile(r"G1 X([\d.]+) Y([\d.]+) Z([\d.]+)")


def point(x, y):
    xy = complex(float(x), float(y))
    # Both endpoints and the entire lift stay in the same decimal decade.
    if not (100 <= xy.real < 1000 and 100 <= xy.imag < 1000):
        raise ValueError(f"unexpected spiral coordinate: {xy}")
    return xy


def lift_points(moves, z):
    """The lift uses default stream precision, not GCodeFormatter."""
    for i, line in enumerate(moves, 1):
        height = f"{z + HOP * (i / SEGMENTS):g}"
        match = XYZ.fullmatch(line)
        if not match or match[3] != height:
            raise ValueError(f"spiral {i}: expected G1 XY Z{height}, got {line[:96]}")
        xy = point(match[1], match[2])
        if line != f"G1 X{xy.real:g} Y{xy.imag:g} Z{height}":
            raise ValueError(f"spiral {i}: unexpected precision: {line[:96]}")
        yield xy


def circle(start, direction):
    # Center one radius to the left of travel; one counterclockwise turn.
    center = start + 1j * RADIUS * direction
    angle = math.atan2((start - center).imag, (start - center).real)
    for i in range(1, SEGMENTS):
        a = angle + math.tau * (i / SEGMENTS)
        yield center + RADIUS * complex(math.cos(a), math.sin(a))
    yield start


def score(points, start, seam, uncertainty):
    """Zero for an exact witness, infinity for an impossible box."""
    delta = seam - start
    length = abs(delta)
    if not length:
        raise ValueError("zero-length spiral approach")
    # A start or seam displacement <= d changes the unit direction by
    # <= 4d / length. Every rotated chord has length <= 2R. Use this
    # bound ONLY to discard impossible boxes, never to accept a point.
    bound = uncertainty * (1 + 8 * RADIUS / length)
    priority = 0
    for got, want in zip(circle(start, delta / length), points, strict=True):
        for a, b in ((got.real, want.real), (got.imag, want.imag)):
            if f"{a:g}" == f"{b:g}":
                continue
            if not float(f"{a - bound:g}") <= b <= float(f"{a + bound:g}"):
                return math.inf
            priority = max(priority, abs(a - b))
    return priority


def compatible(points, seam):
    """Find one common grid witness, not seven independent rounding allowances."""
    # The model lies in [100, 1000) on both axes: six significant digits
    # give 0.001 mm cells. A rectangular seam has the same inset on X/Y.
    cell = (-500, 499)
    pending = [(0, (cell, cell, cell))]
    for _ in range(100_000):
        if not pending:
            return False
        box = heapq.heappop(pending)[1]
        x, y, inset = ((lo + hi + 1) // 2 for lo, hi in box)
        start = points[-1] + complex(x, y) / GRID
        target = seam + complex(inset, inset) / GRID
        d = math.sqrt(2) * max((hi - lo + 1) // 2 for lo, hi in box) / GRID
        priority = score(points, start, target, d)
        if priority == 0:
            return True
        if math.isfinite(priority):
            for child in product(*(halves(lo, hi) for lo, hi in box)):
                heapq.heappush(pending, (priority, child))
    raise ValueError("spiral grid search exhausted")


def halves(lo, hi):
    if lo == hi:
        return [(lo, hi)]
    mid = (lo + hi) // 2
    return [(lo, mid), (mid + 1, hi)]


def check_sequence(moves, travel):
    # The CLI may insert a progress line, but not an intervening motion.
    commands = [
        line
        for line in travel.splitlines()
        if line.startswith(("G0 ", "G1 ", "G2 ", "G3 "))
    ]
    if moves[0] not in commands:
        raise ValueError("spiral interrupted by wipe")
    i = commands.index(moves[0])
    if commands[i : i + len(moves)] != moves:
        raise ValueError(f"interrupted spiral after {commands[i][:96]}")


def destination(line, layer):
    top = str(Decimal(layer) + Decimal(str(HOP))).rstrip("0").rstrip(".")
    arrival = XYZ.fullmatch(line)
    if not arrival or arrival[3] != top.removeprefix("0"):
        raise ValueError(f"expected level approach at Z{top}, got {line[:96]}")
    seam = point(arrival[1], arrival[2])
    if line != f"G1 X{seam.real:g} Y{seam.imag:g} Z{arrival[3]}":
        raise ValueError(f"unexpected seam precision: {line[:96]}")
    return seam


def check(moves, layer, anchor, travel):
    if len(moves) != SEGMENTS + 1:
        raise ValueError(f"expected {SEGMENTS} spiral segments and approach")
    check_sequence(moves, travel)
    points = list(lift_points(moves[:-1], float(layer)))
    close = moves[-2].split()
    if close[1:3] != anchor.split()[1:3]:
        raise ValueError(f"spiral did not return to {anchor[:96]}")
    if not compatible(points, destination(moves[-1], layer)):
        raise ValueError("no common start and seam reproduce the spiral XY")
