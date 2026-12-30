"""Closed controls for ELEGOO's pre-plate export versus the completed plate."""

import json
import sys
from pathlib import Path


def omit_empty_conditions(kind, preset):
    """Only on verified system presets. Never drop a nonempty predicate."""
    result = preset.copy()
    keys = ["compatible_printers_condition"]
    if kind == "filament":
        keys.append("compatible_prints_condition")
    for key in keys:
        if result.pop(key, None) != "":
            raise ValueError(f"expected empty {kind}.{key}")
    return json.dumps(result, sort_keys=True).encode()


def expected_export(mode, source, release):
    """Both inputs have already passed the full pre-plate comparison and pins."""
    if mode == "nozzle-2":
        requested = [*source["filament_map"][:-1], "2"]
        return {**release, "filament_map": requested}
    if mode == "project":
        return {
            **release,
            "filament_map": source["filament_map"],
            "filament_colour_type": source["filament_colour_type"],
            "filament_multi_colour": source["filament_multi_colour"],
        }
    if mode == "omit-empty":
        return {
            **source,
            "inherits_group": release["inherits_group"],
            "different_settings_to_system": release["different_settings_to_system"],
        }
    raise ValueError(mode)


def check_plate_metadata(config, mapping):
    slots = b";" * (len(mapping) + 1)
    lines = config.splitlines()
    for line in (
        b"; filament_map = " + ",".join(mapping).encode(),
        b"; different_settings_to_system = " + slots,
        b"; inherits_group = " + slots,
    ):
        if lines.count(line) != 1:
            raise ValueError(f"missing or ambiguous plate metadata: {line}")


def expected_gcode(mode, baseline, source):
    """Predict exact bytes from the pinned, timestamp-normalized two-bed controls."""
    prefix, config = baseline.split(b"; CONFIG_BLOCK_START\n")
    mapping = source["filament_map"]
    check_plate_metadata(config, mapping)
    # One physical nozzle: even an impossible request must reproduce the
    # original plate byte-for-byte, including the effective map.
    if mode == "nozzle-2":
        return baseline
    lines = config.splitlines(keepends=True)
    if mode == "omit-empty":
        slots = b";" * (len(mapping) + 1)
        lines.remove(b"; compatible_machine_expression_group = " + slots + b"\n")
        lines.remove(b"; compatible_printers_condition = \n")
        group = b";" if len(mapping) == 2 else b'""'
        lines.remove(b"; compatible_process_expression_group = " + group + b"\n")
    # The manufacturer writes these settings in key order. Anchor each new
    # record to its successor rather than ignoring or sorting any output.
    for successor, record in (
        (b"; filament_cooling_before_tower = ", b"; filament_colour_type = 1\n"),
        (b"; filament_multitool_ramming = ", b'; filament_multi_colour = ""\n'),
    ):
        (index,) = [i for i, line in enumerate(lines) if line.startswith(successor)]
        lines.insert(index, record)
    return prefix + b"; CONFIG_BLOCK_START\n" + b"".join(lines)


def replay(target, bed, source, release, data):
    import capture

    baseline = capture.normalized_gcode(data)
    triangles = {"ECC": 12, "ECC2": 24}[target]
    for mode in capture.RESOLUTION_CONTROLS:
        expected = expected_export(mode, source, release)
        # ConfigBase::save_to_json uses sorted keys, tab indentation and a final LF.
        export = json.dumps(expected, ensure_ascii=False, sort_keys=True, indent="\t")
        if capture.run(target, bed, mode) != (export + "\n").encode():
            raise ValueError(f"{target} {bed} {mode}: changed pre-plate export")
        out = Path("/tmp") / bed / mode
        if capture.completed_plate(out)["triangle_count"] != triangles:
            raise ValueError(f"{target} {bed} {mode}: different plate")
        actual = capture.normalized_gcode((out / "plate_1.gcode").read_bytes())
        if actual != expected_gcode(mode, baseline, source):
            raise ValueError(f"{target} {bed} {mode}: changed plate or estimates")
    print(
        f"{target} {bed} NO-GO: project defaults leave 5 differences, omitting "
        "empty conditions leaves 2; only metadata changed. CLI exported nozzle 2 "
        f"without a mapping warning; plate map {','.join(source['filament_map'])}, "
        "identical normalized G-code",
        file=sys.stderr,
    )
