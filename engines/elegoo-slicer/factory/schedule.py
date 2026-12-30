"""Additional checks outside the pinned ELEGOO ordered-path projection."""

import re
from collections import Counter
from decimal import Decimal
from itertools import zip_longest

TOWER = "SET_CONDITION A=WIPE_TOWER"
RETURN = "SET_CONDITION_END A=WIPE_TOWER"
STATS = "SET_PRINT_STATS_INFO"
RUN = re.compile(r"T\d+ Z([\d.]+)")
EVENTS = {
    "Inner wall": ";TYPE:Inner wall",
    "Outer wall": ";TYPE:Outer wall",
    "Tower": TOWER,
    "End tower": RETURN,
}


def startup(target, paths, stats):
    # Both fixtures use the same PLA and temperature for all logical tools.
    first = paths[0].split()[0]
    yield f"M6211 A1 L200 {first} Q210 R210 S210"
    yield first
    yield stats + "0"
    if target == "ECC2":
        # The start template selected the first non-support tool already.
        # set_extruder selects it again, so the matrix diagonal gives L0.
        # Use the source template's rates and temperatures, not the CLI's.
        change = next((s for s in paths if s.startswith("M6211 ")), "")
        pla = re.fullmatch(r"M6211 T[01] L[\d.]+ (M\d+ N\d+ Q210 R240 S210)", change)
        if not pla:
            raise ValueError(f"unexpected source PLA change: {change}")
        yield f"M6211 {first} L0 {pla[1]}"
        yield first


def schedule(target, paths):
    """Merge co-planar model runs, not tower passes, into print layers."""
    layers = {header[1] for line in paths if (header := RUN.fullmatch(line))}
    stats = f"{STATS} TOTAL_LAYER={len(layers)} CURRENT_LAYER="
    yield ";TYPE:Custom"
    yield from startup(target, paths, stats)
    previous = None
    index = 0
    for line in paths:
        if header := RUN.fullmatch(line):
            if header[1] != previous:
                previous = header[1]
                index += 1
                yield ";Z:" + previous
                yield stats + str(index)
        elif line in EVENTS:
            yield EVENTS[line]
        elif line.startswith("M6211 ") or re.fullmatch(r"T\d+", line):
            yield line
    yield ";TYPE:Custom"


def compare_lines(label, source, release):
    for i, (expected, actual) in enumerate(zip_longest(source, release), 1):
        if expected != actual:
            raise ValueError(
                f"{label} at {i}: expected {str(expected)[:100]!r}, "
                f"got {str(actual)[:100]!r}"
            )


def check_events(target, paths, lines):
    markers = (STATS, "M6211", ";Z:", ";TYPE:Custom")
    events = (
        line
        for line in lines
        if line.startswith(markers)
        or line in EVENTS.values()
        or re.fullmatch(r"T\d+", line)
    )
    compare_lines("print schedule", schedule(target, paths), events)


def linear_kind(axes, wiping):
    e = Decimal(axes.get("E", "0"))
    if axes.keys() & {"X", "Y"}:
        return horizontal(e, wiping, "Z" in axes)
    if "Z" in axes:
        return "vertical"
    if "E" in axes:
        return "retract" if e < 0 else "prime"
    if "F" in axes:
        return "feed"
    raise ValueError(f"unclassified motion: {axes}")


def horizontal(e, wiping, has_z):
    if wiping:
        if e > 0:
            raise ValueError("positive XY extrusion inside wipe")
        return "wipe"
    if e < 0:
        raise ValueError("unmarked XY retraction")
    if e:
        return "extrusion"
    return "travel-xyz" if has_z else "travel-xy"


def motion_kind(command, axes, wiping):
    if command == "G1":
        if axes.keys() - set("XYZEF") or ("E" in axes and "Z" in axes):
            raise ValueError(f"unexpected G1 axes: {axes}")
        return linear_kind(axes, wiping)
    if axes.keys() & {"X", "Y", "E"} or not {"I", "J", "Z"} <= axes.keys():
        raise ValueError(f"unexpected arc: {axes}")
    return "arc-lift"


def parse_axes(args):
    axes = {}
    for word in args:
        if word[0] in axes or not re.fullmatch(
            r"[XYZEFIJP]-?(?:\d+\.?\d*|\.\d+)", word
        ):
            raise ValueError(f"unexpected motion word: {word[:96]}")
        axes[word[0]] = word[1:]
    return axes


def motion(line):
    words = line.partition(";")[0].split()
    if not words:
        return None
    command, *args = words
    if command in ("G0", "G91", "M82") or (
        command == "G92" and any(arg[0] in "XYZ" for arg in args)
    ):
        raise ValueError(f"unsupported motion or mode: {line[:96]}")
    if command not in ("G1", "G2", "G3"):
        return None
    return command, parse_axes(args)


def tag_wipes(lines):
    wiping = False
    for line in lines:
        if line in (";WIPE_START", ";WIPE_END"):
            if wiping == (line == ";WIPE_START"):
                raise ValueError(f"unpaired wipe marker: {line}")
            wiping = not wiping
        elif wiping and line.startswith((TOWER, RETURN, ";Z:", ";TYPE:")):
            raise ValueError(f"wipe crosses section: {line}")
        else:
            yield line, wiping
    if wiping:
        raise ValueError("unfinished wipe")


def phases(lines):
    phase = "start"
    layer = None
    for line, wiping in tag_wipes(lines):
        if line.startswith(";Z:"):
            # %g emits 0.2 in the layer tag; GCodeFormatter emits Z.2.
            phase, layer = "model", line[3:].removeprefix("0")
        elif line == TOWER:
            phase = "tower"
        elif line == RETURN:
            phase = "model"
        elif line == ";TYPE:Custom" and layer:
            phase = "end"
        elif move := motion(line):
            yield phase, layer, wiping, move, line


def plate_extrusions(lines, counts):
    """Walk the complete release, including regions skipped in the projection."""
    z = None
    for phase, layer, wiping, (command, axes), line in phases(lines):
        try:
            kind = motion_kind(command, axes, wiping)
        except ValueError as error:
            raise ValueError(
                f"{phase} Z{layer}: {str(error)[:96]}: {line[:96]}"
            ) from None
        z = axes.get("Z", z)
        counts[f"{phase}.{kind}"] += 1
        if phase in ("model", "tower") and kind == "extrusion":
            if z != layer:
                raise ValueError(
                    f"{phase} extrusion at Z{z}, expected Z{layer}: {line[:96]}"
                )
            yield line


def audit(target, paths, body):
    lines = body.splitlines()
    check_events(target, paths, lines)
    counts = Counter()
    # The source projection contains only XY moves and change lifts.
    expected = (
        line
        for line in paths
        if line.startswith("G1 ") and motion_kind(*motion(line), False) == "extrusion"
    )
    compare_lines("plate extrusion", expected, plate_extrusions(lines, counts))
    detail = ", ".join(f"{key}={count}" for key, count in sorted(counts.items()))
    return f"startup and layer events matched; release G1/G2/G3 ({counts.total()}): {detail}"
