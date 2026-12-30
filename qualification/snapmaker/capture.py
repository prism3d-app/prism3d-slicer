"""Capture one fixed Snapmaker release experiment inside its offline image."""

import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

from .diagnostics import release_log

INPUT = Path("/in")
CATALOG = Path("/app/resources/profiles/Snapmaker")
GENERATOR = "Snapmaker Orca 2.4.3"
SYSTEM = ("factory", "triangle", "moved")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def command(out: Path, mode: str) -> list[str]:
    if mode not in ("leaves", "flat", "slice", *SYSTEM):
        raise ValueError(f"Unknown Snapmaker control: {mode}")

    def preset(kind):
        if mode in SYSTEM:
            return str(out / f"{kind}.json")
        path = INPUT / f"{kind}.json"
        if mode == "leaves":
            name = json.loads(path.read_bytes())["name"]
            path = CATALOG / kind / f"{name}.json"
        return str(path)

    return [
        "/app/bin/snapmaker-orca",
        "--load-settings",
        preset("machine") + ";" + preset("process"),
        "--load-filaments",
        preset("filament"),
        "--load-filament-ids",
        "1",
        "--curr-bed-type",
        "Textured PEI Plate",
        "--arrange",
        "0",
        "--orient",
        "0",
        "--datadir",
        str(out),
        "--outputdir",
        str(out),
        "--debug",
        "2",
        "--export-settings",
        str(out / "export.json"),
        *(["--slice", "0"] if mode in ("slice", "factory", "moved") else []),
        str(INPUT / ("moved.stl" if mode == "moved" else "original.stl")),
    ]


def check_loader(trace: str, inventory: str) -> list[str]:
    expected = [row.split()[1] for row in inventory.splitlines()]
    loaded = re.findall(r"calling init: (\S+)", trace)
    if sorted(loaded) != expected:
        raise ValueError("Snapmaker loaded libraries differ from the pinned closure")
    return sorted(re.findall(r"file=(\S+) \[0\];\s+dynamically loaded by", trace))


def run(mode: str, presets: dict[str, bytes] | None = None) -> tuple[bytes, dict]:
    if (mode in SYSTEM) != (presets is not None):
        raise ValueError("Unexpected or missing factory presets")
    out = Path("/tmp") / mode
    args = command(out, mode)
    out.mkdir()
    if presets is not None:
        for kind in ("machine", "process", "filament"):
            (out / f"{kind}.json").write_bytes(presets[kind])
    with (out / "log").open("wb") as log:
        subprocess.run(
            args,
            cwd="/app",
            env={
                "HOME": str(out),
                "LC_ALL": "C",
                "LD_DEBUG": "files",
                "LD_DEBUG_OUTPUT": str(out / "loader"),
            },
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            timeout=25,
            check=True,
        )
    (trace,) = out.glob("loader.*")
    probes = check_loader(trace.read_text(), Path("/var/tmp/libraries").read_text())
    # Drop only Boost's timestamp and thread ID, not severity or message.
    log = re.sub(r"(?m)^\[[\d:. -]+\] \[0x[0-9a-f]+\] ", "", (out / "log").read_text())
    return (out / "export.json").read_bytes(), {
        "dynamicRequests": probes,
        "log": release_log(
            mode, log.strip().splitlines(), len(os.sched_getaffinity(0))
        ),
    }


def check_export(export: dict, selection: dict) -> None:
    for key, value in selection["fields"].items():
        if export[key] != value:
            raise ValueError(f"Snapmaker export disagrees with {key}")
    for key, expected in selection["templateSha256"].items():
        text = export[key]
        if key.startswith("filament_"):
            (text,) = text
        # Reverse only the two observed C-style escapes to compare with the
        # original JSON-decoded template digests. Never change a CLI input.
        if key in ("machine_end_gcode", "change_filament_gcode"):
            if "\\" in text:
                raise ValueError(f"Unexpected escape in Snapmaker export: {key}")
            text = text.replace("\n", r"\n").replace('"', r"\"")
        if digest(text.encode()) != expected:
            raise ValueError(f"Snapmaker template differs: {key}")


def configuration(leaves: bytes, flat: bytes, selection: dict) -> dict:
    raw, export = json.loads(leaves), json.loads(flat)
    check_export(export, selection)
    changes = raw.keys() ^ export.keys()
    changes.update(k for k in raw.keys() & export.keys() if raw[k] != export[k])
    return {
        "leafSha256": digest(leaves),
        "flatSha256": digest(flat),
        "leafKeys": len(raw),
        "flatKeys": len(export),
        "differentKeys": len(changes),
        "leafVsFlat": {
            k: [raw[k], export[k]]
            for k in (
                "gcode_flavor",
                "enable_prime_tower",
                "default_acceleration",
                "single_extruder_multi_material",
                "sparse_infill_pattern",
            )
        },
        "export": {
            k: export[k]
            for k in (
                *selection["fields"],
                "version",
                "initial_layer_print_height",
                "filament_ids",
                "filament_colour",
                "flush_multiplier",
            )
        },
    }


def layer_moves(body: str) -> list[dict[str, float]]:
    _, layers = body.split(";LAYER_CHANGE\n", 1)
    moves = []
    for line in layers.splitlines():
        if line.startswith("G1 "):
            words = line.partition(";")[0].split()[1:]
            moves.append({word[0]: float(word[1:]) for word in words})
    return moves


def motion(body: str) -> dict:
    """Layer G1 counts only: absolute XY, relative extrusion, no arc expansion."""
    moves = layer_moves(body)
    deposits = [m for m in moves if m.get("E", 0) > 0 and ("X" in m or "Y" in m)]
    if not deposits or any("X" not in m or "Y" not in m for m in deposits):
        raise ValueError("Expected explicit XY deposition endpoints on this box")
    return {
        "layerG1": len(moves),
        "xyDeposits": len(deposits),
        "travelG1": sum(
            not m.get("E") and bool(m.keys() & {"X", "Y", "Z"}) for m in moves
        ),
        "depositBounds": {
            axis: [min(m[axis] for m in deposits), max(m[axis] for m in deposits)]
            for axis in "XY"
        },
        "wipes": body.count(";WIPE_START\n"),
        "arcs": len(re.findall(r"(?m)^G[23] ", body)),
    }


def output(data: bytes) -> dict:
    normalized, count = re.subn(
        rb"(?m)^; generated by Snapmaker Orca 2\.4\.3 on \d{4}-\d\d-\d\d at \d\d:\d\d:\d\d$",
        f"; generated by {GENERATOR}".encode(),
        data,
    )
    if count != 1:
        raise ValueError("Missing or ambiguous Snapmaker release generator")
    header, rest = data.decode().split("; EXECUTABLE_BLOCK_START\n")
    body, rest = rest.split("; EXECUTABLE_BLOCK_END\n")
    stats, rest = rest.split("; CONFIG_BLOCK_START\n")
    config, _ = rest.split("; CONFIG_BLOCK_END")
    fields = dict(re.findall(r"(?m)^; (\w+) = (.*)$", config))
    return {
        "generator": GENERATOR,
        "bytes": len(data),
        "normalizedSha256": digest(normalized),
        "executableSha256": digest(body.encode()),
        "effectiveSha256": digest(config.encode()),
        "header": dict(re.findall(r"(?m)^; ([\w ]+): (.*)$", header)),
        "effective": {
            k: fields[k]
            for k in (
                "printer_model",
                "bed_shape",
                "bed_exclude_area",
                "curr_bed_type",
                "extruder_offset",
                "nozzle_diameter",
                "gcode_flavor",
                "enable_prime_tower",
                "first_layer_bed_temperature",
                "first_layer_temperature",
                "layer_height",
                "initial_layer_print_height",
                "use_relative_e_distances",
            )
        },
        "layerZ": re.findall(r"(?m)^;Z:(.*)$", body),
        "motion": motion(body),
        "tools": re.findall(r"(?m)^T\d+$", body),
        "heat": re.findall(r"(?m)^M1(?:04|09|40|90) .*$", body),
        "autoFeed": re.findall(r"(?m)^SM_PRINT_AUTO_FEED EXTRUDER=(\d+)$", body),
        "estimates": dict(re.findall(r"(?m)^; (.+?) = (.*)$", stats)),
    }


def completed_plate(out: Path) -> dict:
    result = json.loads((out / "result.json").read_bytes())
    (plate,) = result["sliced_plates"]
    if result["return_code"] or plate["id"] != 1 or plate["triangle_count"] != 12:
        raise ValueError("Unexpected Snapmaker plate result")
    return plate


def check_controls(
    flat: bytes, sliced: bytes, leaf_log: dict, flat_log: dict, slice_log: dict
) -> None:
    if flat != sliced:
        raise ValueError(
            f"settings export drift: flat={digest(flat)}, slice={digest(sliced)}"
        )
    if leaf_log != flat_log or flat_log["log"] != slice_log["log"]:
        # Keep the private files and full settings inside the release container.
        # Include the loader probes too: only a slice can legitimately add requests.
        logs = {"leaves": leaf_log, "flat": flat_log, "slice": slice_log}
        raise ValueError(f"release diagnostic drift: {json.dumps(logs)[:2048]}")


def capture() -> dict:
    selection = json.loads((INPUT / "selection.json").read_bytes())
    leaves, leaf_log = run("leaves")
    flat, flat_log = run("flat")
    sliced, slice_log = run("slice")
    check_controls(flat, sliced, leaf_log, flat_log, slice_log)
    out = Path("/tmp/slice")
    plate = completed_plate(out)
    return {
        "distribution": "snapmaker-orca",
        "decision": "no-go",
        "plateSha256": selection["plateSha256"],
        "catalog": selection["catalog"],
        "diagnostics": slice_log["log"],
        "exportDynamicRequests": flat_log["dynamicRequests"],
        "sliceDynamicRequests": slice_log["dynamicRequests"],
        "plateWarning": plate["warning_message"],
        "configuration": configuration(leaves, flat, selection),
        "gcode": output((out / "plate_1.gcode").read_bytes()),
    }


if __name__ == "__main__":
    print(json.dumps(capture(), indent=2, sort_keys=True))
