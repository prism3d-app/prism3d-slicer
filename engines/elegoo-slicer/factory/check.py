"""Compare complete factory and release settings, not a subset of preset fields."""

import hashlib
import json
import sys
from pathlib import Path


def pinned(data, expected):
    actual = hashlib.sha256(data).hexdigest()
    if actual != expected:
        raise ValueError(f"expected {expected}, got {actual}")
    return json.loads(data)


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
    if source.keys() - release.keys() != factory_only.keys() or any(
        source[key] != value for key, value in factory_only.items()
    ):
        raise ValueError("unexpected factory-only settings")
    if release.keys() - source.keys() != cli_only.keys() or any(
        release[key] != value for key, value in cli_only.items()
    ):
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
        value = flat[key]
        if not isinstance(value, list) or len(value) != 1 or release[key] != value * 2:
            raise ValueError(f"not an identical second value: {key}")


def check_plate(target, bed, control, pins, bundle):
    import capture

    source = pinned(bundle[f"{target}_{bed}"].encode(), pins["source"])
    release = pinned(capture.run(target, bed, "factory"), pins["release"])
    compare(target, source, release)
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
    delta = capture.changed(flat, release)
    print(
        f"{target} {bed} NO-GO: {len(delta)} changes vs flattened control; "
        f"radius 65 -> 68; factory vs CLI: {len(capture.changed(source, release))} "
        "differences; executable block identical",
        file=sys.stderr,
    )


def main(target):
    import capture

    pins = json.loads(Path("/pins.json").read_bytes())[target]
    bundle = json.load(sys.stdin)
    prepare(target, bundle, pins, Path("/tmp/presets"))
    control = capture.report(target)
    for bed in ("textured", "cool"):
        check_plate(target, bed, control, pins[bed], bundle)
    print(json.dumps(control, indent=2, sort_keys=True))


if __name__ == "__main__":
    main(*sys.argv[1:])
