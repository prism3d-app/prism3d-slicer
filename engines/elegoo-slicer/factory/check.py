"""Compare complete factory and release settings, not a subset of preset fields."""

import hashlib
import json
import re
import sys
from collections import Counter
from decimal import Decimal
from itertools import pairwise
from pathlib import Path

if __package__:
    from . import departure, resolution, schedule, spiral
else:
    import departure
    import resolution
    import schedule
    import spiral


def pinned(data, expected):
    actual = hashlib.sha256(data).hexdigest()
    if actual != expected:
        raise ValueError(f"expected {expected}, got {actual}")
    return json.loads(data)


def only_in(left, right):
    return {key: left[key] for key in left.keys() - right.keys()}


def compare(target, source, release):
    """Exact differences between full_config(false) and the pre-plate CLI export."""
    count = {"ECC": 1, "ECC2": 2}[target]
    factory_only = {"filament_colour_type": ["1"], "filament_multi_colour": [""]}
    cli_only = {
        "compatible_machine_expression_group": [""] * (count + 2),
        "compatible_printers_condition": "",
        "compatible_process_expression_group": [""] * count,
        "different_settings_to_system": [""] * (count + 2),
        "inherits_group": [""] * (count + 2),
    }
    if only_in(source, release) != factory_only:
        raise ValueError("unexpected factory-only settings")
    if only_in(release, source) != cli_only:
        raise ValueError("unexpected CLI-only settings")
    if source["filament_map"] != ["1"] * count or release["filament_map"] != ["1"]:
        raise ValueError("unexpected logical tool mapping")
    common = (source.keys() & release.keys()) - {"filament_map"}
    changed = sorted(k for k in common if source[k] != release[k])
    if changed:
        raise ValueError(f"factory vs CLI: {changed}")


def prepare(target, bundle, pins, folder):
    # save_to_json serializes options, not the collection type or Preset::filament_id.
    # Take the inherited ID from the source export, never the flattened control.
    source = pinned(bundle[target + "_textured"].encode(), pins["textured"]["source"])
    folder.mkdir()
    for kind in ("machine", "process", "filament"):
        preset = json.loads(bundle[f"{target}_{kind}"])
        preset["type"] = kind
        if kind == "filament":
            preset["filament_id"] = source["filament_ids"][0]
        data = json.dumps(preset, sort_keys=True).encode()
        pinned(data, pins[kind])
        (folder / f"{kind}.json").write_bytes(data)
        if kind in ("process", "filament"):
            copy = resolution.omit_empty_conditions(kind, preset)
            (folder / f"{kind}-omit-empty.json").write_bytes(copy)
        if target == "ECC2" and kind == "process":
            (folder / "no-slowdown.json").write_bytes(disable_slowdown(data))


def disable_slowdown(data):
    """Flip one serialized boolean in a pinned process preset or CLI export."""
    enabled = b'"enable_overhang_speed": "1"'
    if data.count(enabled) != 1:
        raise ValueError("expected one enabled overhang speed setting")
    return data.replace(enabled, b'"enable_overhang_speed": "0"')


def check_slowdown_delta(baseline, control):
    """After timestamp normalization only the CONFIG_BLOCK setting may change."""
    prefix, config = baseline.split(b"; CONFIG_BLOCK_START\n")
    lines = config.splitlines(keepends=True)
    enabled = b"; enable_overhang_speed = 1\n"
    if lines.count(enabled) != 1:
        raise ValueError("missing or ambiguous overhang speed metadata")
    lines[lines.index(enabled)] = b"; enable_overhang_speed = 0\n"
    if control != prefix + b"; CONFIG_BLOCK_START\n" + b"".join(lines):
        raise ValueError("unexpected overhang speed G-code delta")


def check_single_box(bed, pins):
    """Remove only the white object and assignment, not its filament slot."""
    import capture

    pinned(capture.run("ECC2", bed, "one-box"), pins["release"])
    single = Path("/tmp") / bed / "one-box"
    if capture.completed_plate(single)["triangle_count"] != 12:
        raise ValueError("expected only the black box")
    gcode, variant = capture.output((single / "plate_1.gcode").read_bytes())
    if variant["normalized_sha256"] != pins["one_box"]:
        raise ValueError("changed single-box G-code")
    if (
        gcode["tools"] != ["T0", "T0"]
        or gcode["effective"]["enable_prime_tower"] != "0"
    ):
        raise ValueError("expected only T0 and no tower")


def check_warning_controls(bed, pins, source, export, data):
    import capture

    if source["filament_type"] != ["PLA", "PLA"] or source["enable_support"] != "0":
        raise ValueError("expected two PLA entries and supports off")
    check_single_box(bed, pins)

    # Keep both boxes, colour assignments and changes. Do not silence the baseline.
    if capture.run("ECC2", bed, "no-slowdown") != disable_slowdown(export):
        raise ValueError("unexpected overhang speed settings delta")
    pair = Path("/tmp") / bed / "no-slowdown"
    if capture.completed_plate(pair)["triangle_count"] != 24:
        raise ValueError("expected both boxes")
    check_slowdown_delta(
        capture.normalized_gcode(data),
        capture.normalized_gcode((pair / "plate_1.gcode").read_bytes()),
    )
    print(
        f"ECC2 {bed} NO-GO: first-material warnings with PLA;PLA: "
        "2 for two boxes, 1 for black only, 0 for both without overhang slowdown; "
        "only slowdown metadata changed in the two-box G-code",
        file=sys.stderr,
    )


def repeated_singleton(value, pair):
    return isinstance(value, list) and len(value) == 1 and pair == value * 2


def check_control(target, flat, release):
    """No lost keys. Only clearance and repeated singletons may change."""
    if (flat["extruder_clearance_radius"], release["extruder_clearance_radius"]) != (
        "65",
        "68",
    ):
        raise ValueError("unexpected clearance radius")
    added = release.keys() - flat.keys()
    repeated = {
        key
        for key in flat
        if key != "extruder_clearance_radius" and flat[key] != release[key]
    }
    if (len(added), len(repeated)) != {"ECC": (25, 0), "ECC2": (24, 59)}[target]:
        raise ValueError("unexpected control delta")
    for key in repeated:
        if not repeated_singleton(flat[key], release[key]):
            raise ValueError(f"not an identical second value: {key}")


def collect_move(moves, line):
    if re.fullmatch(r"G1 X[\d.]+ Y[\d.]+ E[\d.]+", line):
        moves.append(line)
    elif " E" in line and (" X" in line or " Y" in line):
        raise ValueError(f"unexpected wall move: {line}")


def executable(data):
    _, rest = data.decode().split("; EXECUTABLE_BLOCK_START\n")
    body, _ = rest.split("; EXECUTABLE_BLOCK_END\n")
    return body


def release_walls(target, data):
    """Project the pinned executable block into tool-major order, not print order."""
    layers = {"ECC": {"T0": {}}, "ECC2": {"T0": {}, "T1": {}}}[target]
    z = tool = moves = None
    for line in executable(data).splitlines():
        if line.startswith(";Z:"):
            z, moves = line[3:], None
        elif re.fullmatch(r"T\d+", line):
            tool, moves = line, None
        elif line in (";TYPE:Inner wall", ";TYPE:Outer wall"):
            moves = []
            layers[tool].setdefault(z, []).append((line[6:], moves))
        elif line.startswith((";TYPE:", ";WIPE_START")):
            moves = None
        elif moves is not None and line.startswith(("G1 ", "G2 ", "G3 ")):
            collect_move(moves, line)
    return wall_trace(layers)


def layer_trace(tool, z, walls):
    expected = ["Outer wall"] if z == "1" else ["Inner wall", "Outer wall"]
    if [role for role, _ in walls] != expected:
        raise ValueError(f"{tool} Z{z}: unexpected perimeter sequence")
    yield f"{tool} Z{z}"
    for role, moves in walls:
        if len(moves) != 4:
            raise ValueError(f"{tool} Z{z}: incomplete square")
        yield role
        yield from moves


def wall_trace(layers):
    lines = []
    for tool, by_z in layers.items():
        if list(by_z) != ["0.2", "0.4", "0.6", "0.8", "1"]:
            raise ValueError(f"{tool}: unexpected wall layers")
        for z, walls in by_z.items():
            lines.extend(layer_trace(tool, z, walls))
    return "\n".join(lines) + "\n"


def compare_walls(target, bed, trace, data):
    expected = release_walls(target, data)
    if trace != expected:
        raise ValueError(f"{target} {bed}: source and release wall traces differ")
    print(
        f"{target} {bed} NO-GO: {trace.count('G1 ')} identical wall XY/E moves, "
        f"trace SHA-256 {hashlib.sha256(trace.encode()).hexdigest()}",
        file=sys.stderr,
    )


def xy_move(line):
    return line.startswith(("G0 ", "G1 ", "G2 ", "G3 ")) and (
        " X" in line or " Y" in line
    )


def change_lift(lines, change):
    # The CLI can insert a time estimate between the lift and change.
    lift = change - 1
    if lift >= 0 and re.fullmatch(r"M73 P\d+ R\d+", lines[lift]):
        lift -= 1
    if lift < 0 or not lines[lift].startswith("G1 Z"):
        raise ValueError("missing change lift")
    return lines[lift]


def change_lines(lines):
    changes = [i for i, line in enumerate(lines) if line.startswith("M6211 ")]
    tools = [i for i, line in enumerate(lines) if re.fullmatch(r"T\d+", line)]
    if tools != [i + 1 for i in changes]:
        raise ValueError("unpaired change tool")
    if not changes:
        return [], lines
    (i,) = changes
    return [change_lift(lines, i), lines[i], lines[i + 1]], lines[i + 2 :]


def tower_trace(block):
    """Project the type 2 generator, not approach hops or exit retractions."""
    _, body = block.split("; CP TOOLCHANGE START\n")
    change, lines = change_lines(body.partition(";WIPE_START\n")[0].splitlines())
    # Keep every translated tower XY command including F, E and whitespace.
    moves = [line for line in lines if xy_move(line)]
    if not moves:
        raise ValueError("empty tower")
    return ["Tower", *change, *moves, "End tower"]


def source_paths(trace):
    model, *blocks = trace.split("Tower\n")
    lines = model.splitlines()
    for block in blocks:
        tower, model = block.split("End tower\n")
        lines.extend(tower_trace(tower))
        lines.extend(model.splitlines())
    return lines


def outside_wipes(body):
    """Keep moves on both sides of each retraction, but not the wipe itself."""
    for line, wiping in schedule.tag_wipes(body.splitlines()):
        if not wiping:
            yield line


def model_moves(body, role):
    for line in outside_wipes(body):
        # Keep the fill entry after the outer wall, not wall-to-wall travel.
        motion = xy_move(line) and (role != "Inner wall" or " E" in line)
        width = not role.endswith(" wall") and line.startswith(";WIDTH:")
        if motion or width:
            yield line


NUMBER = r"(?:\d+(?:\.\d+)?|\.\d+)"


def source_seam(lines):
    """Recover the fixed upper-right start, not the clipped last endpoint."""
    points = []
    for line in lines:
        move = re.fullmatch(rf"G1 X({NUMBER}) Y({NUMBER}) E{NUMBER}", line)
        if not move:
            raise ValueError(f"expected rectangular wall extrusion: {line}")
        points.append(move.groups())
    (left, top), (x2, bottom), (right, y3), (x4, clipped) = points
    if (x2, y3, x4) != (left, bottom, right) or not (
        Decimal(left) < Decimal(right)
        and Decimal(bottom) < Decimal(clipped) < Decimal(top)
    ):
        raise ValueError("expected counterclockwise rectangle with a clipped seam")
    return f"X{right} Y{top}"


def travel_position(line):
    move = re.fullmatch(rf"G1 (X{NUMBER} Y{NUMBER})(?: Z({NUMBER}))?(?: F\d+)?", line)
    if not move:
        raise ValueError(f"unexpected approach move: {line}")
    return move.groups()


def approach(moves, kind):
    """A slope may precede the final G1 at the same height."""
    if len(moves) not in (1, 2):
        raise ValueError(f"expected direct or sloped {kind} arrival")
    xy, z = travel_position(moves[-1])
    if kind == "wall" and z:
        raise ValueError(f"unexpected {kind} arrival: {moves[-1]}")
    if len(moves) == 2:
        _, slope = travel_position(moves[0])
        if not slope or slope != z:
            raise ValueError(f"unexpected {kind} approach: {moves}")
    return kind, xy


def last_xy(body, default):
    return next((s for s in reversed(body.splitlines()) if xy_move(s)), default)


def wall_arrival(before, kind, z, previous):
    """Travel precedes the destination TYPE."""
    moves = [line for line in outside_wipes(before) if xy_move(line)]
    if kind == "layer" and previous is not None:
        # A layer-change wipe moves the start after the ;Z: tag.
        wiped, _, travel = before.rpartition(";WIPE_END")
        spiral.check(moves, z, last_xy(wiped, previous), travel)
        return approach(moves[-1:], "spiral")
    elif kind == "wall":
        # Four inner edges, then one short move. Do not lose a detour or
        # accept an entry embedded in the middle of the preceding loop.
        if len(moves) != 5 or any(" E" not in line for line in moves[:4]):
            raise ValueError("expected one inner-to-outer travel after four edges")
        moves = moves[4:]
    return approach(moves, kind)


def arrival(before, kind, z, previous, tool):
    try:
        return wall_arrival(before, kind, z, previous)
    except ValueError as error:
        moves = [s[:96] for s in before.splitlines() if xy_move(s)]
        raise ValueError(
            f"{tool} Z{z} {kind}: {str(error)[:180]}; last XY: {moves[-10:]}"
        ) from None


def release_model(model, tool, z, entry, arrivals, previous=None):
    """One uninterrupted model run. Wall completeness is also checked per tool."""
    if re.search(r"(?m)^T\d+$", model):
        raise ValueError("unexpected tool change outside tower")
    started = False
    for before, section in pairwise(model.split(";TYPE:")):
        role, body = section.split("\n", 1)
        if role in ("Inner wall", "Outer wall"):
            kind = "wall" if started else entry
            arrivals.append(arrival(before, kind, z, previous, tool))
            if not started:
                yield f"{tool} Z{z}"
                started = True
        elif role == "Custom":
            continue
        elif role not in (
            "Bottom surface",
            "Top surface",
            "Internal solid infill",
            "Gap infill",
        ):
            raise ValueError(f"unexpected feature: {role}")
        yield role
        yield from model_moves(body, role)


def release_paths(target, body, arrivals):
    start, *layers = body.split(";Z:")
    *_, tool = re.findall(r"(?m)^T\d+$", start)
    previous = None
    for layer in layers:
        z, body = layer.split("\n", 1)
        model, *blocks = body.split("SET_CONDITION A=WIPE_TOWER\n")
        yield from release_model(model, tool, z, "layer", arrivals, previous)
        for block in blocks:
            tower, model = block.split("SET_CONDITION_END A=WIPE_TOWER\n")
            trace = tower_trace(tower)
            yield from trace
            tool = next((line for line in trace if re.fullmatch(r"T\d+", line)), tool)
            yield from release_model(model, tool, z, "tower", arrivals)
        if target == "ECC2":
            previous = last_xy(body, "")


def compare_arrivals(paths, arrivals):
    walls = [i for i, role in enumerate(paths) if role in ("Inner wall", "Outer wall")]
    if not walls:
        raise ValueError("missing scheduled walls")
    counts = Counter()
    for i, (kind, xy) in zip(walls, arrivals, strict=True):
        seam = source_seam(paths[i + 1 : i + 5])
        if xy != seam:
            raise ValueError(f"{kind} arrival at {paths[i]}: expected {seam}, got {xy}")
        counts[kind] += 1
    counts["layer"] += counts["spiral"]
    return counts


def compare_paths(target, bed, trace, data):
    actual = source_paths(trace)
    arrivals = []
    body = executable(data)
    expected = release_paths(target, body, arrivals)
    schedule.compare_lines(f"{target} {bed}: scheduled paths differ", actual, expected)
    counts = compare_arrivals(actual, arrivals)
    summary = schedule.audit(target, actual, body)
    exits = departure.compare(actual, body)
    digest = hashlib.sha256(("\n".join(actual) + "\n").encode()).hexdigest()
    print(
        f"{target} {bed} NO-GO: {sum(s.startswith('G1 ') for s in actual)} identical "
        f"scheduled G1 lines, {actual.count('Tower')} tower blocks, SHA-256 {digest}; "
        f"{actual.count('Internal solid infill')} interior and "
        f"{actual.count('Gap infill')} gap runs; wall arrival XY: "
        f"{counts['layer']} layer, {counts['tower']} tower, {counts['wall']} wall; "
        f"{counts['spiral']} segmented layer lifts; "
        f"{exits}; {summary}; not full travel/export",
        file=sys.stderr,
    )


def check_rib(target, bed, control, pins, bundle):
    import capture

    pinned(capture.run(target, bed, "rib"), pins["release"])
    out = Path("/tmp") / bed / "rib"
    if capture.completed_plate(out)["triangle_count"] != control["triangles"]:
        raise ValueError("different rib plate")
    data = (out / "plate_1.gcode").read_bytes()
    _, variant = capture.output(data)
    if variant["normalized_sha256"] != pins["rib"]:
        raise ValueError("changed rib G-code or estimates")
    compare_paths(target, bed + " rib", bundle[f"{target}_{bed}.rib"], data)


def check_baseline(target, bed, control, pins, release):
    """Bind the factory-fed plate to its full G-code pin and flattened control."""
    import capture

    out = Path("/tmp") / bed / "factory"
    if capture.completed_plate(out)["triangle_count"] != control["triangles"]:
        raise ValueError("different plate")
    data = (out / "plate_1.gcode").read_bytes()
    gcode, variant = capture.output(data)
    if gcode != control["gcode"] or variant["normalized_sha256"] != pins["normalized"]:
        raise ValueError("changed G-code or estimates")
    if variant["executable_sha256"] != control["beds"][bed]["executable_sha256"]:
        raise ValueError("executable block differs from flattened control")
    flat = json.loads((out.parent / "slice/export.json").read_bytes())
    check_control(target, flat, release)
    if data.splitlines().count(b"; extruder_clearance_radius = 68") != 1:
        raise ValueError("clearance not in G-code metadata")
    return data, capture.changed(flat, release)


def check_plate(target, bed, control, pins, bundle, mode):
    import capture

    source = pinned(bundle[f"{target}_{bed}"].encode(), pins["source"])
    export = capture.run(target, bed, "factory")
    release = pinned(export, pins["release"])
    compare(target, source, release)
    data, delta = check_baseline(target, bed, control, pins, release)
    resolution.replay(target, bed, source, release, data)
    if target == "ECC2":
        check_warning_controls(bed, pins, source, export, data)
    if mode in ("--walls", "--paths"):
        compare_walls(target, bed, bundle[f"{target}_{bed}.walls"], data)
    if mode == "--paths":
        compare_paths(target, bed, bundle[f"{target}_{bed}.paths"], data)
        check_rib(target, bed, control, pins, bundle)
    print(
        f"{target} {bed} NO-GO: {len(delta)} changes vs flattened control; "
        f"radius 65 -> 68; factory vs CLI: {len(capture.changed(source, release))} "
        "differences; executable block identical",
        file=sys.stderr,
    )


def main(target, mode):
    import capture

    pins = json.loads(Path("/pins.json").read_bytes())[target]
    bundle = json.load(sys.stdin)
    prepare(target, bundle, pins, Path("/tmp/presets"))
    control = capture.report(target)
    for bed in ("textured", "cool"):
        check_plate(target, bed, control, pins[bed], bundle, mode)
    print(json.dumps(control, indent=2, sort_keys=True))


if __name__ == "__main__":
    main(*sys.argv[1:])
