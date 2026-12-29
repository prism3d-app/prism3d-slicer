"""Reproduce the U1 no-go. Zero means the evidence matches, not permission to slice."""

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

from engines.orca.native import verify
from tools.ci import compare_orca_u1 as u1

from . import inputs

MACHINE = "Snapmaker U1 (0.4 nozzle)"
PLA = "Generic PLA @U1 0.4 nozzle"
TEMPLATES = (
    "machine_start_gcode",
    "machine_end_gcode",
    "change_filament_gcode",
    "before_layer_change_gcode",
    "layer_change_gcode",
    "machine_pause_gcode",
)
TEMPERATURES = (
    "textured_plate_temp",
    "textured_plate_temp_initial_layer",
    "nozzle_temperature",
    "nozzle_temperature_initial_layer",
)
MACHINE_FIELDS = (
    "printable_area",
    "printable_height",
    "nozzle_diameter",
    "extruder_offset",
    "gcode_flavor",
)


def indexed(files: dict[str, bytes]) -> dict:
    """Index only locked members. Never search other catalogs for missing names."""
    catalogs = {Path(k).stem: json.loads(v) for k, v in files.items() if "/" not in k}
    records = {}
    for path, data in files.items():
        vendor, _, subpath = path.partition("/")
        if not subpath or subpath.startswith("filament/filament_"):
            continue  # catalog or vendor rule, not a preset
        record = json.loads(data)
        key = record["type"], record["name"]
        entries = catalogs[vendor][record["type"] + "_list"]
        matches = [r["sub_path"] for r in entries if r["name"] == record["name"]]
        if matches != [subpath] or key in records:
            raise ValueError(f"Unlisted or ambiguous preset: {path}")
        records[key] = record
    return records


def overlay(records: dict, kind: str, name: str) -> dict:
    """Inspect explicit parent/child values only. Not Orca defaults or normalization."""
    chain = {}
    while name:
        if name in chain or (kind, name) not in records:
            raise ValueError(f"Broken {kind} chain: {name}")
        record = records[kind, name]
        chain[name] = record
        name = record.get("inherits")
    settings = {}
    for record in reversed(chain.values()):
        settings.update(record)
    return settings


def check_box(machine: dict, mesh: bytes) -> None:
    verify.check(mesh, verify.MESHES["original"], "U1 plate")
    # This fixture has a rectangular print area and no interior exclusion.
    if machine["bed_exclude_area"] != ["0x0"]:
        raise ValueError("Unreviewed bed exclusions")
    corners = [tuple(map(float, xy.split("x"))) for xy in machine["printable_area"]]
    (left, bottom), (right, low), (high, top), (west, north) = corners
    if (left, bottom, right, top) != (west, low, high, north):
        raise ValueError("Expected a rectangular bed")
    height = float(machine["printable_height"])
    for face in struct.iter_unpack("<12x9f2x", mesh[84:]):
        for i in (0, 3, 6):
            x, y, z = face[i : i + 3]
            if not (left <= x <= right and bottom <= y <= top and 0 <= z <= height):
                raise ValueError("Box outside the selected bed")


def templates(machine: dict, filament: dict) -> dict:
    # Hash decoded strings without interpreting literal escapes or expanding macros.
    strings = {k: machine[k] for k in TEMPLATES}
    for key in ("filament_start_gcode", "filament_end_gcode"):
        (strings[key],) = filament[key]
    return {k: hashlib.sha256(v.encode()).hexdigest() for k, v in strings.items()}


def check_machine(machine: dict, model: dict, process_name: str) -> None:
    expected = {
        "printer_model": model["name"],
        "printer_variant": "0.4",
        "nozzle_diameter": ["0.4"] * 4,
        "extruder_offset": ["0x0"] * 4,
        "default_bed_type": "Textured PEI Plate",
        "default_print_profile": process_name,
    }
    for field, value in expected.items():
        if machine[field] != value:
            raise ValueError(f"Incompatible U1 machine: {field}")


def selection(files: dict[str, bytes], process_name: str, mesh: bytes) -> dict:
    records = indexed(files)
    machine = overlay(records, "machine", MACHINE)
    process = overlay(records, "process", process_name)
    filament = overlay(records, "filament", PLA)
    check_machine(machine, records["machine_model", "Snapmaker U1"], process_name)
    check_box(machine, mesh)
    if (
        process["layer_height"] != "0.2"
        or filament["filament_type"] != ["PLA"]
        or any(MACHINE not in p["compatible_printers"] for p in (process, filament))
    ):
        raise ValueError("Incompatible U1 selection")
    return {
        "plateSha256": verify.MESHES["original"],
        "catalog": json.loads(files["Snapmaker.json"])["version"],
        "presetIds": [p["setting_id"] for p in (machine, process, filament)],
        "requestedTool": 0,
        "templateSha256": templates(machine, filament),
        "fields": {
            "printer_settings_id": MACHINE,
            "print_settings_id": process_name,
            "filament_settings_id": [PLA],
            "curr_bed_type": machine["default_bed_type"],
            **{k: machine[k] for k in MACHINE_FIELDS},
            **{k: process[k] for k in ("layer_height", "enable_prime_tower")},
            **{k: filament[k] for k in TEMPERATURES},
        },
    }


def check_stock_settings(settings: dict, selected: dict) -> None:
    for key, value in selected["fields"].items():
        # Stock expands this single PLA's temperature to both extruder variants.
        if key in ("nozzle_temperature", "nozzle_temperature_initial_layer"):
            value = value * 2
        if settings[key] != value:
            raise ValueError(f"Stock helper differs from profile: {key}")
    if templates(settings, settings) != selected["templateSha256"]:
        raise ValueError("Stock templates changed")


def stock_comparison(root: Path, selected: dict) -> dict:
    native = root / "native"
    worker_sha = inputs.stock_worker(root)
    check_stock_settings(json.loads((native / "original.json").read_bytes()), selected)
    result = json.loads((root / "browser.json").read_bytes())["stock"]["original"]
    reference = u1.read_plan(native / "original.gcode")
    worker = u1.inspect(result["gcode"].encode())
    comparison = u1.compare(reference, worker, "original")
    changed = [item["layer"] for item in comparison["layers"] if item["xyz"]]
    if (
        result["log"]
        or worker.effective != verify.EFFECTIVE
        or comparison["wasm"]["commands"] != u1.BLOCKED_WASM["original"]
        or changed != [1, 2, 3, 11, 12, 13]
    ):
        raise ValueError("Expected the frozen stock refusal, not a new comparison")
    return {
        "native": comparison["native"],
        "nativeElfSha256": verify.REFERENCE.read_text().split()[0],
        "wasm": comparison["wasm"],
        "wasmSha256": worker_sha,
        "estimates": u1.ESTIMATES,
        "first": comparison["first"],
        "xyzLayers": changed,
        "decision": "no-go: stock worker differs from stock native",
    }


def baseline(archives: Path, stock_run: Path) -> dict:
    native = stock_run / "native"
    verify.verify(native)
    mesh = (native / "original.stl").read_bytes()
    snap, release = inputs.snapmaker(archives)
    vendor = selection(snap, f"0.20mm Standard @{MACHINE}", mesh)
    stock = selection(inputs.stock(archives), f"0.20 Standard @{MACHINE}", mesh)
    return {
        "snapmaker-orca": {
            "source": inputs.SNAP,
            "profiles": inputs.PROFILES,
            "release": release,
            "inputs": vendor,
            "expectedGenerator": "Snapmaker Orca 2.4.3",
            "native": None,
            "wasm": None,
            "decision": "no-go: no admitted Snapmaker runtime or browser candidate; retain settings",
        },
        "orca": {
            "source": inputs.STOCK,
            "inputs": stock,
            "generator": "OrcaSlicer 2.5.5",
            **stock_comparison(stock_run, stock),
        },
        "differentTemplates": [
            k
            for k, digest in vendor["templateSha256"].items()
            if digest != stock["templateSha256"][k]
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", type=Path)
    parser.add_argument("stock_run", type=Path)
    args = parser.parse_args()
    try:
        report = baseline(args.archives, args.stock_run)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Cannot reproduce U1 evidence: {error}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
