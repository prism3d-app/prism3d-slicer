"""Check local factory exports against the two offline release replays."""

import hashlib
import json
import re
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile

# Release --export-settings before per-plate processing. Order in vectors matters.
EXPORTS = {
    "comparison": {
        "source": "8fb5d71afc04ce442cad14e9c1a4848bfafaa424a30ee99838a1549606bcdf0c",
        "single": "046007af4d60f1e543338122d732df7332e8cb9108a5159b8b6019f183712b7d",
        "pair": "d4ef9daf095b40eb13971d37e7aabeaeed79b04c9db67bf3c024939fb1458fd2",
        "retarget": "5255b137b140af890b0e733dd2bffe71d6081c8497cb53139f8303c1482f69f0",
    },
    "factory": {
        "source": "3b7184faf1c67fb34c56c13330bd8afd5a58d8a553ebf90c343f486e1f0f9c77",
        "single": "861f78fe27dbd81f9bb99cc4997cdc923e13a9b29911d0ee73c5013dd7bbde81",
        "pair": "400e0a5df9b0fda6feff1c0b07e6072d14d24cafd711abbfcb0e43292dbebafb",
        "retarget": "8d9170ce8c55cbcc808953877331bc096cf1e94b450db74ea3ed1ab84917d174",
    },
}


def encoded(value):
    return json.dumps(value, sort_keys=True).encode()


def differences(native, export):
    return {
        "onlySource": sorted(native.keys() - export.keys()),
        "onlyRelease": sorted(export.keys() - native.keys()),
        "changed": sorted(
            k for k in native.keys() & export.keys() if native[k] != export[k]
        ),
    }


def check_project(native, export, project):
    # These must match even where other native and CLI options diverge.
    for key in (
        "printer_settings_id",
        "print_settings_id",
        "filament_settings_id",
        "filament_ids",
        "filament_self_index",
        "filament_colour",
        "flush_volumes_matrix",
        "extruder_nozzle_count",
        "extruder_nozzle_volume_type",
        "extruder_offset",
    ):
        if native[key] != export[key]:
            raise ValueError(f"Factory mismatch: {key}")
    expected = export.copy()
    if native["printer_model"] == "Bambu Lab H3C":
        # CLI dense indices, no physical AMS, and split_nozzle_stats_for_export.
        expected.update(
            ams_nozzle_idx=["-1"],
            extruder_nozzle_diameter=native["extruder_nozzle_diameter"],
            extruder_nozzle_stats=["Standard#9"],
            extruder_nozzle_stats_new=native["extruder_nozzle_stats_new"],
        )
    if project != expected:
        raise ValueError(f"Unexpected 3MF settings: {differences(expected, project)}")


def check_source_project(native, project):
    # The source starts with a full rack, unlike the CLI settings export.
    expected = native.copy()
    if native["printer_model"] == "Bambu Lab H3C":
        expected.update(
            ams_nozzle_idx=["-1"],
            extruder_nozzle_slot=[],
            extruder_nozzle_stats=["Standard#9"],
        )
    if project != expected:
        raise ValueError(f"Source 3MF settings: {differences(expected, project)}")


def wall_bounds(role, block):
    # Only the four straight, positive extrusions of these boxes. The seam
    # stops short of closing the loop, so compare extrema, not path length.
    moves = re.split(
        r"(?m)^; (?:FEATURE:|WIPE_START|object ids of)", block, maxsplit=1
    )[0]
    points = re.findall(r"(?m)^G1 X([\d.]+) Y([\d.]+) E([\d.]+)$", moves)
    if len(points) != 4 or any(Decimal(e) <= 0 for _, _, e in points):
        raise ValueError("Expected four wall extrusions")
    x, y, _ = zip(*points, strict=True)
    xs, ys = list(map(Decimal, x)), list(map(Decimal, y))
    return [role, min(xs), min(ys), max(xs), max(ys)]


def object_labels(header, gcode):
    labels = re.findall(r"(?m)^; model label id: ([\d,]+)$", header)
    if labels:
        (ids,) = labels
        objects = ids.split(",")
    else:
        objects = list(set(re.findall(r"(?m)^; OBJECT_ID: (\d+)$", gcode)))
        if len(objects) != 1:
            raise ValueError("Missing plate labels")
    if len(set(objects)) != len(objects):
        raise ValueError("Duplicate labels")
    return objects


def release_layers(gcode):
    header, *layers = gcode.split("; CHANGE_LAYER\n")
    if not layers:
        raise ValueError("Missing layers")
    objects = object_labels(header, gcode)
    output = {label: [] for label in objects}
    for layer in layers:
        tags = re.match(r"; Z_HEIGHT: ([\d.]+)\n; LAYER_HEIGHT: ([\d.]+)\n", layer)
        if not tags:
            raise ValueError("Missing layer heights")
        _, *parts = re.split(r"(?m)^; OBJECT_ID: (\d+)\n", layer)
        seen = parts[::2]
        if sorted(seen) != sorted(objects):
            raise ValueError("Unexpected layer objects")
        for label, block in zip(seen, parts[1::2], strict=True):
            _, *walls = re.split(r"(?m)^; FEATURE: (Inner|Outer) wall\n", block)
            output[label].append(
                {
                    "z": Decimal(tags[1]),
                    "height": Decimal(tags[2]),
                    "walls": [
                        wall_bounds(role, moves)
                        for role, moves in zip(walls[::2], walls[1::2], strict=True)
                    ],
                }
            )
    return list(output.values())


def source_layer(native, dx, dy):
    # Bambu SCALING_FACTOR = 1e-5 mm. Only XY is rounded, to the CLI's
    # three decimal places. Keep the unrounded integer evidence pinned too.
    def mm(value):
        return Decimal(value) / 100000

    walls = []
    for role, x0, y0, x1, y1 in native["walls"]:
        walls.append(
            [
                role,
                round(mm(x0) - dx, 3),
                round(mm(y0) - dy, 3),
                round(mm(x1) - dx, 3),
                round(mm(y1) - dy, 3),
            ]
        )
    return {"z": mm(native["z"]), "height": mm(native["height"]), "walls": walls}


def compare_walls(source, gcode, offsets):
    # GCode::point_to_gcode subtracts the physical extruder offset. Both
    # filaments use the same extruder here; P1S is 0x2, H3C is 0x0.
    (offset,) = offsets
    dx, dy = map(Decimal, offset.split("x"))
    count = 0
    for slot, (part, layers) in enumerate(
        zip(source, release_layers(gcode), strict=True), 1
    ):
        if part["filament"] != slot:
            raise ValueError("Wrong source wall filament")
        for native, release in zip(part["layers"], layers, strict=True):
            expected = source_layer(native, dx, dy)
            if not expected["walls"] or release != expected:
                raise ValueError(f"Slot {slot} wall mismatch: {expected} vs {release}")
            count += len(expected["walls"])
    return count


def check_export(mode):
    name = {"source": "P1S", "pair": "pair"}.get(mode, "H3C")
    factory = json.loads(Path("/factory.json").read_bytes())
    native = factory[name]
    root = Path("/in")
    catalog = hashlib.sha256((root / "catalog.sha256").read_bytes()).hexdigest()
    metadata = json.loads((root / "profiles.json").read_bytes())
    variant = "factory" if metadata["catalogSha256"] == catalog else "comparison"
    export = json.loads(Path("export.json").read_bytes())
    pin = hashlib.sha256(encoded(export)).hexdigest()
    if pin != EXPORTS[variant][mode]:
        raise ValueError(f"Unreviewed {variant} {mode} export: {pin}")
    with ZipFile("plate.3mf") as archive:
        project = json.loads(archive.read("Metadata/project_settings.config"))
        walls = compare_walls(
            factory[name + "_walls"],
            archive.read("Metadata/plate_1.gcode").decode(),
            native["extruder_offset"],
        )
    check_project(native, export, project)
    return {
        "variant": variant,
        "matchedWallBounds": walls,
        "export": pin,
        "project": hashlib.sha256(encoded(project)).hexdigest(),
        "union": len(native.keys() | export.keys()),
        **differences(native, export),
    }


def cli_leaf(native, target, key, expected_name, version):
    preset = native[f"{target}_{key}"]
    if (
        preset["name"] != expected_name
        or preset["version"] != version
        or preset["from"] != "system"
    ):
        raise ValueError("Wrong factory leaf")
    if key in ("machine", "process"):
        return {**preset, "type": key}
    # The serializer stores the inherited ID on the project, not the leaf.
    project = native["pair" if key == "matte" else target]
    materials = zip(
        project["filament_settings_id"], project["filament_ids"], strict=True
    )
    (filament_id,) = [fid for name, fid in materials if name == expected_name]
    return {**preset, "type": "filament", "filament_id": filament_id}


def stage():
    from presets import MODELS, VERSION, digest, validate_options

    root = Path("/in")
    native = json.loads(Path("/factory.json").read_bytes())
    metadata = json.loads((root / "profiles.json").read_bytes())
    metadata["catalogSha256"] = digest((root / "catalog.sha256").read_bytes())
    for target in MODELS:
        pins = metadata["targets"][target]
        for key, pin in pins.items():
            preset = cli_leaf(native, target, key, pin["id"], VERSION)
            validate_options(preset, pins["machine"]["id"])
            data = encoded(preset)
            (root / target / f"{key}.json").write_bytes(data)
            pin["sha256"] = digest(data)
    (root / "profiles.json").write_bytes(encoded(metadata))


if __name__ == "__main__":
    stage()
