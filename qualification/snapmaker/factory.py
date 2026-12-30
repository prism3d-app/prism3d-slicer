"""Replay the source system presets against the isolated release and #70."""

import json
import sys
from pathlib import Path

from . import capture

EXCLUSION = "[error]   calc_exclude_triangles:Unable to create exclude triangles"
TRIANGLE = ["2x2", "12x2", "2x12"]


def pinned(data: bytes, expected: str) -> dict:
    actual = capture.digest(data)
    if actual != expected:
        raise ValueError(f"expected {expected}, got {actual}")
    return json.loads(data)


def prepare(bundle: dict, pins: dict) -> tuple[dict, dict[str, bytes]]:
    source = pinned(bundle["source"].encode(), pins["source"])
    presets = {}
    for kind in ("machine", "process", "filament"):
        # save_to_json writes typed settings, not Preset collection metadata.
        preset = json.loads(bundle[kind])
        preset["type"] = kind
        if kind == "filament":
            (preset["filament_id"],) = source["filament_ids"]
        data = json.dumps(preset, sort_keys=True).encode()
        pinned(data, pins[kind])
        presets[kind] = data
    return source, presets


def changed(left: dict, right: dict) -> set[str]:
    return (left.keys() ^ right.keys()) | {
        k for k in left.keys() & right.keys() if left[k] != right[k]
    }


def inherited_values(leaves: dict, flat: dict) -> set[str]:
    """55 changed values; the 56th key is an added, empty CLI condition."""
    drift = changed(leaves, flat)
    condition = "compatible_printers_condition"
    if len(drift) != 56 or flat.keys() != leaves.keys() | {condition}:
        raise ValueError("unexpected leaf drift")
    if (leaves["gcode_flavor"], flat["gcode_flavor"]) != ("marlin", "klipper"):
        raise ValueError("unexpected firmware dialect")
    if condition in leaves or flat[condition] != "":
        raise ValueError("unexpected printer condition")
    return drift - {condition}


def check_drift(leaves: dict, flat: dict, source: dict, release: dict) -> None:
    """Account for the inherited values. compare() checks CLI-only metadata."""
    values = inherited_values(leaves, flat)
    expanded = changed(flat, source) & values
    if len(expanded) != 15 or changed(source, release) & values:
        raise ValueError("unexpected factory drift")
    for key in expanded:
        value = flat[key]
        if not isinstance(value, list) or len(value) != 1 or source[key] != value * 2:
            raise ValueError(f"not a repeated process value: {key}")


def compare(source: dict, release: dict) -> None:
    """Compare the entire union, including absent vs empty and vector lengths."""
    cli_only = {
        "compatible_machine_expression_group": [""] * 3,
        "compatible_printers_condition": "",
        "compatible_process_expression_group": [""],
        "different_settings_to_system": [""] * 3,
        "inherits_group": [""] * 3,
    }
    shared = {
        "filament_multi_colors": (["#F2754E"], [""]),
        "nozzle_volume_type": (["standard"], ["standard"] * 4),
        "overhang_totally_speed": (["10", "10"], ["10"]),
    }
    if source.keys() ^ release.keys() != cli_only.keys():
        raise ValueError("unexpected factory/CLI key set")
    if any(release.get(k) != v for k, v in cli_only.items()):
        raise ValueError("unexpected CLI metadata")
    if changed(source, release) != shared.keys() | cli_only.keys():
        raise ValueError("unexpected factory/CLI differences")
    for key, pair in shared.items():
        if (source[key], release[key]) != pair:
            raise ValueError(f"unexpected factory/CLI values: {key}")


def check_triangle(release: dict, triangle: dict, log: dict, control: dict) -> None:
    if release["bed_exclude_area"] != ["0x0"] or triangle != release | {
        "bed_exclude_area": TRIANGLE
    }:
        raise ValueError("unexpected diagnostic control settings")
    diagnostics = control["diagnostics"].copy()
    diagnostics.remove(EXCLUSION)
    if log != {"log": diagnostics, "dynamicRequests": control["exportDynamicRequests"]}:
        raise ValueError("unexpected triangle diagnostics")


def diagnose(presets: dict, release: dict, control: dict, pins: dict) -> None:
    # One nondegenerate, counter-clockwise triangle away from the box.
    # Export only: never slice the changed bed.
    machine = json.loads(presets["machine"])
    machine["bed_exclude_area"] = TRIANGLE
    variant = json.dumps(machine, sort_keys=True).encode()
    pinned(variant, pins["triangleMachine"])
    data, log = capture.run("triangle", presets | {"machine": variant})
    check_triangle(release, pinned(data, pins["triangle"]), log, control)


def read_plate(out: Path, log: dict, control: dict) -> bytes:
    plate = capture.completed_plate(out)
    if plate["warning_message"] != control["plateWarning"] or log != {
        "log": control["diagnostics"],
        "dynamicRequests": control["sliceDynamicRequests"],
    }:
        raise ValueError(
            f"unexpected {out.name} diagnostics: {plate['warning_message']} {log}"
        )
    return (out / "plate_1.gcode").read_bytes()


def check_plate(log: dict, control: dict, pins: dict) -> None:
    # Only byte count and hashes covering the changed metadata may differ.
    actual = capture.output(read_plate(Path("/tmp/factory"), log, control))
    metadata = pins["gcode"]
    if metadata.keys() != {"bytes", "normalizedSha256", "effectiveSha256"}:
        raise ValueError("unexpected G-code pin set")
    if actual != control["gcode"] | metadata:
        raise ValueError("unexpected factory G-code")


def replay(bundle: dict) -> tuple[dict, dict[str, bytes]]:
    pins = json.loads(Path("/pins.json").read_bytes())
    source, presets = prepare(bundle, pins)
    selection = json.loads((capture.INPUT / "selection.json").read_bytes())
    capture.check_export(source, selection)
    control = capture.capture()
    data, log = capture.run("factory", presets)
    release = pinned(data, pins["release"])
    capture.check_export(release, selection)
    leaves = json.loads(Path("/tmp/leaves/export.json").read_bytes())
    flat = json.loads(Path("/tmp/flat/export.json").read_bytes())
    check_drift(leaves, flat, source, release)
    compare(source, release)
    check_plate(log, control, pins)
    diagnose(presets, release, control, pins)
    print(
        "U1 NO-GO: Klipper; 56 drift keys: 40 exact, 15 repeated, 1 empty CLI "
        f"condition; source vs CLI: 8 differences over {len(release)} keys; "
        "same executable block; exclusion error absent only on triangle control",
        file=sys.stderr,
    )
    return control, presets


if __name__ == "__main__":
    report, _ = replay(json.load(sys.stdin))
    print(json.dumps(report, indent=2, sort_keys=True))
