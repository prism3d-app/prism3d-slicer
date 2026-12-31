"""Offline H3C route analysis, independent of the retired source probe."""

import math


def start_x_interval(destination_y, printed_y):
    """Invert the right-edge crossing, holding the reconstructed box fixed."""
    left, right = 9.939, 42.020
    # At fixed destination Y, the entry Y decreases as the start X grows.
    # Stay strictly inside the printed 0.001 mm bin to avoid rounding ties.
    rise = printed_y - destination_y
    if not 0.0005 < rise < 265 - destination_y - 0.0005:
        raise ValueError("Not an interior crossing")
    area = (right - left) * (265 - destination_y)
    return left + area / (rise + 0.0005), left + area / (rise - 0.0005)


def shared_control(crossings):
    intervals = [start_x_interval(*pair) for pair in crossings]
    lower = max(lo for lo, _ in intervals)
    upper = min(hi for _, hi in intervals)
    # Select a simple witness, not an estimate of the release process's X.
    x = math.floor(lower) + 1
    if x >= upper or x + 1 < upper:
        raise ValueError("Expected one shared whole-mm control")
    return lower, upper, x


if __name__ == "__main__":
    raise SystemExit("Bambu source control retired; offline analysis only")
