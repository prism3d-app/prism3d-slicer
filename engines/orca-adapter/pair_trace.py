"""Compare the locked two-box driver's stderr to independent box predictions."""

import re
from collections import Counter

from tools.ci.orca_cli.wipe.width import outer_wall

ARITY = {b"width": 4, b"wall": 4, b"wipe": 1}
HEX = re.compile(rb"-?0x[0-9a-f](?:\.[0-9a-f]{1,13})?p[+-][0-9]{1,4}")


def predictions():
    # No tool or layer IDs are present. Test both candidate caps without
    # assigning a row to a filament, or inferring an instruction from a value.
    cases = {"width": {}, "wallFlow": {}, "wall": {}, "wipe": {}}
    for fused, label in ((False, "separate"), (True, "fused")):
        edge, wall = outer_wall(fused)
        cases["width"][edge] = label
        cases["wallFlow"][wall[:3]] = label
        for cap in (12, 18):
            feed = cap / wall[2] * 60
            cases["wall"][(*wall[:3], feed)] = f"{label}{cap}"
            cases["wipe"][(feed,)] = f"{label}{cap}"
    return cases


def parse(kind, words):
    if len(words) != ARITY[kind] or not all(HEX.fullmatch(word) for word in words):
        raise ValueError("invalid pair trace row")
    try:
        return tuple(float.fromhex(word.decode("ascii")) for word in words)
    except OverflowError:
        raise ValueError("invalid pair trace exponent") from None


def summarize(data):
    cases = predictions()
    counts = {name: Counter() for name in cases}
    unclassified = 0
    for line in data.splitlines():
        parts = line.split()
        if not parts or parts[0] not in ARITY:
            unclassified += 1
            continue
        kind = parts[0].decode("ascii")
        values = parse(parts[0], parts[1:])
        counts[kind][cases[kind].get(values, "other")] += 1
        if kind == "wall":
            counts["wallFlow"][cases["wallFlow"].get(values[:3], "other")] += 1
    if not all(counts.values()):
        raise ValueError("missing pair trace class")
    return {**counts, "unclassified": unclassified}
