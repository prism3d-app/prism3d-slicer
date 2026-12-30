"""Reconstruct the clipped outer wall → fill transition on the Centauri plates."""

from decimal import ROUND_HALF_UP, Decimal

if __package__:
    from . import schedule
else:
    import schedule

# Pinned machine and process chains shared by both targets and both PLA slots.
MIN_TRAVEL = Decimal("0.8")
WIPE = Decimal("1.2")
RETRACT = Decimal("0.8")
HOP = Decimal("0.4")
WIPE_SPEED = 500  # 100% of travel speed, mm/s
RETRACT_SPEED = 30  # same on restart


def axis(value, digits=3):
    """GCodeFormatter emits XYZ at three places and E at five, without padding."""
    rounded = value.quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP)
    if not rounded:
        return "0"
    return format(rounded, "f").rstrip("0").rstrip(".").removeprefix("0")


def xy(move):
    motion = schedule.motion(move)
    if not motion or not {"X", "Y"} <= motion[1].keys():
        raise ValueError(f"expected complete source XY: {move[:96]}")
    _, axes = motion
    return Decimal(axes["X"]), Decimal(axes["Y"])


def distance(dx, dy):
    return (dx * dx + dy * dy).sqrt()


def wipe(first, last):
    # Wipe::wipe replaces the seam with the actual clipped end, then
    # follows the stored loop *forward* toward its first extrusion endpoint.
    x, y = xy(last)
    left, top = xy(first)
    dx, dy = left - x, top - y
    length = distance(dx, dy)
    if length <= WIPE:
        raise ValueError("expected a single-segment outer wall wipe")
    scale = WIPE / length
    return f"X{axis(x + scale * dx)} Y{axis(y + scale * dy)}"


def transition(wall, travel, z, feed):
    """Predict the motion and wipe markers after the fourth edge, before TYPE."""
    x, y = xy(wall[-1])
    tx, ty = xy(travel)
    destination = f"G1 X{axis(tx)} Y{axis(ty)}"
    if distance(tx - x, ty - y) < MIN_TRAVEL:
        return [f"{destination} F{60 * WIPE_SPEED}"]

    during = WIPE * RETRACT_SPEED / WIPE_SPEED
    before = RETRACT - during
    retract_feed = f"F{60 * RETRACT_SPEED}"
    # CoolingBuffer removes a repeated F, including on the hop and descent.
    speed = "" if feed == retract_feed else " " + retract_feed
    return [
        f"G1 E-{axis(before, 5)}{speed}",
        ";WIPE_START",
        f"G1 F{60 * WIPE_SPEED}",
        f"G1 {wipe(wall[0], wall[-1])} E-{axis(during, 5)}",
        ";WIPE_END",
        f"{destination} Z{axis(z + HOP)}",
        f"G1 Z{axis(z)}",
        f"G1 E{axis(RETRACT, 5)} {retract_feed}",
    ]


def outer_walls(paths):
    """Read model runs from the source projection, never the CLI geometry."""
    run = None
    for i, line in enumerate(paths):
        if header := schedule.RUN.fullmatch(line):
            run = header
        elif line == "Outer wall":
            if not run or i + 5 >= len(paths) or not paths[i + 5].startswith("G1 X"):
                raise ValueError("missing source layer or fill travel")
            yield run, paths[i + 1 : i + 5], paths[i + 5]


def last_feed(lines, default):
    for line in reversed(lines):
        if (move := schedule.motion(line)) and "F" in move[1]:
            return "F" + move[1]["F"]
    return default


def release_walls(body):
    # An outer wall can inherit the previous feed when CoolingBuffer
    # removed the redundant speed command.
    feed = None
    for section in body.split(";TYPE:"):
        lines = section.splitlines()
        if section.startswith("Outer wall\n"):
            commands = [
                s
                for s in lines
                if s.startswith(("G0 ", "G1 ", "G2 ", "G3 ", "G10", "G11", ";WIPE_"))
            ]
            if commands and commands[0].startswith("G1 F"):
                feed = commands.pop(0)[3:]
            yield commands, feed
        feed = last_feed(lines, feed)


def compare(paths, body):
    # The destination's TYPE is emitted *after* travel and unretraction.
    wipes = direct = 0
    pairs = zip(outer_walls(paths), release_walls(body), strict=True)
    for (run, wall, travel), (lines, feed) in pairs:
        moves = transition(wall, travel, Decimal(run[1]), feed)
        schedule.compare_lines(f"{run[0]} outer wall to fill", [*wall, *moves], lines)
        if ";WIPE_START" in moves:
            wipes += 1
        else:
            direct += 1
    return f"outer wall to fill: {wipes} wipe/hop, {direct} direct"
