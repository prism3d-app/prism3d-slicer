"""Predict the native trace for the box outer walls on layers 2–15 only."""

import math
import struct


def binary32(value: float) -> float:
    return struct.unpack("f", struct.pack("f", value))[0]


def outer_wall(contracted: bool) -> tuple[tuple[float, ...], tuple[float, ...]]:
    # VariableWidth.cpp:78. For these operands binary64 holds the exact
    # product and sum of the binary32 inputs; this is not a general fmaf.
    spacing = binary32(377079 * binary32(1e-6))
    height = binary32(0.2)
    corner = 1 - math.pi / 4
    correction = height * binary32(corner)
    width = binary32(spacing + (correction if contracted else binary32(correction)))

    # Flow::mm3_per_mm narrows to float before GCode applies filament flow
    # and limits the requested wall speed to 12 mm³/s.
    area = binary32(height * (width - height * corner))
    effective = area * 0.98
    feed = 12 / effective * 60
    return (377079, spacing, height, width), (width, area, effective, feed)


def check_trace(text: str, contracted: bool) -> None:
    widths, wall = outer_wall(contracted)
    rows = []
    for line in text.splitlines():
        label, *values = line.split()
        rows.append((label, tuple(map(float.fromhex, values))))

    # Four edge widths per layer, then a wall and two wipes per layer.
    # The first layer uses a different height and is not volumetrically capped.
    edges, speeds = rows[: 4 * 15], rows[4 * 15 :]
    if edges[4:] != [("width", widths)] * (4 * 14):
        raise ValueError("unexpected variable-width trace")
    if [k for k, _ in speeds] != ["wall", "wipe", "wipe"] * 15:
        raise ValueError("unexpected wall/wipe sequence")
    if speeds[3::3] != [("wall", wall)] * 14:
        raise ValueError("unexpected wall flow or speed")
    if speeds[4::3] != [("wipe", (wall[-1],))] * 14:
        raise ValueError("wipe did not retain the wall feed")
