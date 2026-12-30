"""Run inside the isolated release container only."""

import json
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

from fixtures import BEDS, MODELS, digest

WARNING_CONTROLS = {"one-box": 1, "no-slowdown": 0}
RESOLUTION_CONTROLS = ("project", "omit-empty", "nozzle-2")
FACTORY_MODES = ("factory", "rib", *WARNING_CONTROLS, *RESOLUTION_CONTROLS)
SLICE_MODES = ("slice", *FACTORY_MODES)


def meshes(target, mode):
    if mode in WARNING_CONTROLS and target != "ECC2":
        raise ValueError("warning controls require Carbon 2")
    black = f"/in/{target}.stl" if mode == "rib" else f"/in/{target}/black.stl"
    if target == "ECC2" and mode != "one-box":
        return [black, f"/in/{target}/white.stl"]
    return [black]


def resolution_options(target, mode):
    if mode == "nozzle-2":
        # Deliberately impossible on either printer. Release diagnostic only.
        return ["--filament-map", "1,2" if target == "ECC2" else "2"]
    if mode in ("project", "omit-empty"):
        return [
            "--filament-map",
            "1,1" if target == "ECC2" else "1",
            "--filament-colour-type",
            "1",
            "--filament-multi-colour",
            '""',
        ]
    return []


def command(target, bed, mode, out):
    inputs = Path("/in") / target
    multi = target == "ECC2"
    count = 2 if multi else 1
    objects = meshes(target, mode)

    def preset(kind):
        path = inputs / f"{kind}.json"
        if mode == "no-slowdown" and kind == "process":
            return "/tmp/presets/no-slowdown.json"
        if mode == "omit-empty" and kind in ("process", "filament"):
            return f"/tmp/presets/{kind}-omit-empty.json"
        if mode in FACTORY_MODES:
            return f"/tmp/presets/{kind}.json"
        if mode == "leaves":
            name = json.loads(path.read_bytes())["name"]
            return f"/app/resources/profiles/Elegoo/{kind}/{target}/{name}.json"
        return str(path)

    # Compare the two resolutions without a palette. Only ask for colour
    # calculation on full presets: raw leaves lack required filament vectors.
    action = []
    if mode in SLICE_MODES:
        action = [
            "--filament-colour",
            "#000000;#FFFFFF" if multi else "#000000",
            "--slice",
            "0",
        ]
    return [
        "/app/bin/elegoo-slicer",
        "--load-settings",
        preset("machine") + ";" + preset("process"),
        "--load-filaments",
        ";".join([preset("filament")] * count),
        "--load-filament-ids",
        "1,2" if len(objects) == 2 else "1",
        "--curr-bed-type",
        BEDS[bed],
        "--wipe-tower-x",
        "30",
        "--wipe-tower-y",
        "170",
        "--arrange",
        "0",
        "--orient",
        "0",
        "--datadir",
        str(out),
        "--outputdir",
        str(out),
        "--logfile",
        str(out / "cli.log"),
        "--debug",
        "2",
        "--export-settings",
        str(out / "export.json"),
        *resolution_options(target, mode),
        *action,
        *objects,
    ]


def run(target, bed, mode):
    out = Path("/tmp") / bed / mode
    out.mkdir(parents=True)
    with (out / "console").open("wb") as console:
        subprocess.run(
            command(target, bed, mode, out),
            cwd=out,
            env={
                "HOME": str(out),
                "LC_ALL": "C",
                "LD_LIBRARY_PATH": "/app/lib/orca-runtime:/app/bin",
            },
            stdin=subprocess.DEVNULL,
            stdout=console,
            stderr=subprocess.STDOUT,
            check=True,
            timeout=25,
        )
        if console.tell():
            raise ValueError(f"{target} {bed} {mode}: unexpected CLI console output")
    log = (out / "cli.log").read_text().splitlines()
    if not log or log[0] != "cli mode, Current ElegooSlicer Version 1.5.3.5":
        raise ValueError(log)
    if mode in SLICE_MODES:
        check_warnings(target, log[1:], mode)
    elif log[1:] != ["no filament colors found in projects"]:
        raise ValueError(log)
    return (out / "export.json").read_bytes()


def check_warnings(target, warnings, mode="slice"):
    warning = (
        "SupportSpotsGenerator does not currently handle different materials "
        "properly, only first will be used"
    )
    count = {"ECC": 0, "ECC2": WARNING_CONTROLS.get(mode, 2)}[target]
    if warnings != [warning] * count:
        raise ValueError(f"{target} {mode}: unexpected CLI diagnostics: {warnings}")
    if warnings:
        print(f"{target} {mode} NO-GO: {warning} ({count})", file=sys.stderr)


def changed(left, right):
    missing = left.keys() ^ right.keys()
    return missing | {k for k in left.keys() & right.keys() if left[k] != right[k]}


def check_presets(inputs, export, count):
    """Check native serialization including exact templates, not just preset names."""
    keys = {
        "machine": (
            "printer_model nozzle_diameter default_bed_type extruder_offset printable_area "
            "bed_exclude_area wipe_distance machine_load_filament_time machine_unload_filament_time"
        ),
        "process": "initial_layer_print_height layer_height default_acceleration enable_prime_tower",
        "filament": (
            "filament_density filament_diameter pressure_advance nozzle_temperature "
            "nozzle_temperature_initial_layer textured_plate_temp textured_plate_temp_initial_layer "
            "cool_plate_temp cool_plate_temp_initial_layer"
        ),
    }
    for kind, fields in keys.items():
        preset = json.loads((inputs / f"{kind}.json").read_bytes())
        for field in fields.split() + [k for k in preset if k.endswith("_gcode")]:
            expected = preset[field]
            if kind == "filament":
                expected = expected * count
            if export[field] != expected:
                raise ValueError(f"CLI disagrees with {kind}.{field}")


def configuration(inputs, count, leaves, flat, sliced):
    raw, prepared, export = map(json.loads, (leaves, flat, sliced))
    check_presets(inputs, export, count)
    if changed(prepared, export) != {"filament_colour", "flush_volumes_matrix"}:
        raise ValueError("unexpected palette delta")
    fields = (
        "filament_ids",
        "filament_density",
        "textured_plate_temp_initial_layer",
        "printer_structure",
        "wipe_distance",
        "default_acceleration",
    )
    return {
        "different_keys": len(changed(raw, prepared)),
        "leaf_vs_flattened": {k: [raw[k], prepared[k]] for k in fields},
        "export_keys": len(export),
        "export": {
            k: export[k]
            for k in (
                "version",
                "printer_settings_id",
                "print_settings_id",
                "filament_settings_id",
                "enable_prime_tower",
                "filament_map",
                "filament_colour",
                "flush_multiplier",
                "flush_volumes_matrix",
                "wipe_tower_x",
                "wipe_tower_y",
                "nozzle_temperature_initial_layer",
                "nozzle_temperature",
                "extruder_offset",
            )
        },
    }


def bounds(points):
    xs, ys = zip(*points)
    return [min(xs), min(ys), max(xs), max(ys)]


def move_parameters(line):
    words = line.partition(";")[0].split()
    return {p[0]: float(p[1:]) for p in words[1:]}


def extrusion_endpoints(lines):
    """Endpoints only, for this release's absolute XY, relative E fixtures."""
    x = y = tool = feature = None
    for line in lines:
        if line.startswith(";TYPE:"):
            feature = line[6:]
        if re.fullmatch(r"T\d+", line):
            tool = line
        if not line.startswith(("G1 ", "G2 ", "G3 ")):
            continue
        args = move_parameters(line)
        x, y = args.get("X", x), args.get("Y", y)
        if line.startswith("G1 ") and args.get("E", 0) > 0 and args.keys() & {"X", "Y"}:
            yield feature, tool, (x, y)


def paths(lines):
    points = defaultdict(list)
    for feature, tool, point in extrusion_endpoints(lines):
        points[(feature, tool)].append(point)
    return {
        f"{feature} {tool}": bounds(xy)
        for (feature, tool), xy in points.items()
        if feature in ("Outer wall", "Prime tower", "Custom")
    }


def normalized_gcode(data):
    normalized, n = re.subn(
        rb"(?m)^; generated by ElegooSlicer 1\.5\.3\.5 on \d{4}-\d\d-\d\d at \d\d:\d\d:\d\d$",
        b"; generated by ElegooSlicer 1.5.3.5",
        data,
    )
    if n != 1:
        raise ValueError("missing or ambiguous release header")
    return normalized


def output(data):
    normalized = normalized_gcode(data)
    _, rest = data.decode().split("; EXECUTABLE_BLOCK_START\n")
    body, footer = rest.split("; EXECUTABLE_BLOCK_END\n")
    stats, config = footer.split("; CONFIG_BLOCK_START\n")
    lines = body.splitlines()
    first_wipe = body.split(";WIPE_START\n", 1)[1].split(";WIPE_END", 1)[0]
    variant = {
        "bytes": len(data),
        "normalized_sha256": digest(normalized),
        "executable_sha256": digest(body.encode()),
        "heat": re.findall(r"(?m)^M1(?:04|09|40|90) S\d+.*$", body),
        "effective_bed": re.findall(r"(?m)^; curr_bed_type = (.*)$", config),
        "first_layer_bed_temperature": re.findall(
            r"(?m)^; first_layer_bed_temperature = (.*)$", config
        ),
    }
    common = {
        "layer_z": re.findall(r"(?m)^;Z:(.*)$", body),
        "moves": {
            g: sum(line.startswith(g + " ") for line in lines)
            for g in ("G1", "G2", "G3")
        },
        "positive_e_xy_bounds": paths(lines),
        "wipe_count": lines.count(";WIPE_START"),
        "first_wipe": first_wipe.strip().splitlines(),
        "service_moves": re.findall(
            r"(?m)^(?:G180 |M729 |M749|G1 X\d+ Y-|G1 Y26).*$", body
        ),
        "wipe_coordinates": re.findall(r"(?m)^; wipe_tower_([xy]) = (.*)$", config),
        "tools": re.findall(r"(?m)^T\d+$", body),
        "flush": re.findall(r"(?m)^M6211 (.*)$", body),
        "estimates": dict(
            line[2:].split(" = ", 1) for line in stats.strip().splitlines()
        ),
        "effective": dict(
            re.findall(
                r"(?m)^; (first_layer_temperature|"
                r"printer_model|nozzle_diameter|extruder_offset|filament_map|filament_colour|"
                r"flush_volumes_matrix|enable_prime_tower|machine_load_filament_time|"
                r"machine_unload_filament_time|wipe_distance|bed_shape|bed_exclude_area) = (.*)$",
                config,
            )
        ),
    }
    return common, variant


def completed_plate(out):
    result = json.loads((out / "result.json").read_bytes())
    (plate,) = result["sliced_plates"]
    if result["return_code"] or plate["id"] != 1 or plate["warning_message"]:
        raise ValueError(result)
    return plate


def capture(target, bed):
    inputs = Path("/in") / target
    count = 2 if target == "ECC2" else 1
    leaves, flat, sliced = (
        run(target, bed, mode) for mode in ("leaves", "flat", "slice")
    )
    out = Path("/tmp") / bed / "slice"
    plate = completed_plate(out)
    gcode, bed_result = output((out / "plate_1.gcode").read_bytes())
    variant = {
        **bed_result,
        "leaf_only_sha256": digest(leaves),
        "flattened_sha256": digest(flat),
        "colour_export_sha256": digest(sliced),
        "export_bed": json.loads(sliced)["curr_bed_type"],
    }
    common = {
        "inputs": {p.name: digest(p.read_bytes()) for p in inputs.iterdir()},
        "triangles": plate["triangle_count"],
        "warnings": (out / "cli.log").read_text().splitlines()[1:],
        "configuration": configuration(inputs, count, leaves, flat, sliced),
        "gcode": gcode,
    }
    return common, variant


def report(target):
    if target not in MODELS:
        raise ValueError(target)
    common, textured = capture(target, "textured")
    other, cool = capture(target, "cool")
    if common != other:
        raise ValueError("unexpected difference between bed runs")
    return {**common, "beds": {"textured": textured, "cool": cool}}


if __name__ == "__main__":
    print(json.dumps(report(*sys.argv[1:]), indent=2, sort_keys=True))
