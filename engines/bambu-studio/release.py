"""Private driver for the pinned Bambu CLI, run only in the offline container."""

import json
import os
import subprocess
import sys
from pathlib import Path

from evidence import inspect, require
from presets import MODELS, VERSION, digest

BOXES = (
    "bc0670b2d5dcdb71ac3a77d1a72c193d7e192d58b828f792ee4861df060308df",
    "a0edc944228fef6fdf47e646f3309584a219d1a7cdcd0aae53acd2ac4ec1b855",
)


def slice_plate(mode):
    target = "P1S" if mode == "source" else "H3C"
    root = Path("/in") / target
    machine = json.loads((root / "machine.json").read_bytes())
    filaments = [root / "basic.json"]
    if mode == "pair":
        filaments.append(root / "matte.json")
    colors = ["#000000", "#FFFFFF"][: len(filaments)]
    options = []
    if target == "H3C":
        types = machine["default_nozzle_volume_type"]
        (count,) = machine["extruder_max_nozzle_count"]
        require(len(types) == int(count), "Incomplete H3C rack")
        options.extend(
            [
                "--extruder-nozzle-count",
                count,
                "--extruder-nozzle-volume-type",
                ",".join(types),
            ]
        )
    files = ["source.3mf"]
    if mode != "retarget":
        files = [f"box{i}.stl" for i in range(len(filaments))]
        options.extend(["--load-filament-ids", "1,2" if mode == "pair" else "1"])
    args = [
        "/app/bin/bambu-studio",
        "--debug",
        "2",
        "--datadir",
        ".",
        "--outputdir",
        ".",
        "--load-settings",
        f"{root}/machine.json;{root}/process.json",
        "--load-filaments",
        ";".join(map(str, filaments)),
        "--curr-bed-type",
        "Textured PEI Plate",
        "--filament-colour",
        ";".join(colors),
        "--arrange",
        "0",
        "--orient",
        "0",
        "--export-settings",
        "export.json",
        "--slice",
        "0",
        "--export-3mf",
        "plate.3mf",
        *options,
        *files,
    ]
    warnings = execute(args, target)
    resolved = [json.loads(f.read_bytes()) for f in filaments]
    expected = {
        "version": VERSION,
        "printer_model": machine["printer_model"],
        "printer_settings_id": machine["name"],
        "print_settings_id": machine["default_print_profile"],
        "filament_settings_id": [f["name"] for f in resolved],
        "filament_ids": [f["filament_id"] for f in resolved],
        "filament_colour": colors,
        "nozzle_diameter": ["0.4"],
        "curr_bed_type": "Textured PEI Plate",
    }
    if target == "H3C":
        expected["extruder_nozzle_volume_type"] = machine["default_nozzle_volume_type"]
    if mode == "pair":
        # Same canonicalization as core/compare.py. Record the input identity
        # before command rejection can prevent the settings comparison.
        export = json.loads(Path("export.json").read_bytes())
        pin = digest(json.dumps(export, sort_keys=True).encode())
        print("H3C pair release settings SHA-256", pin, file=sys.stderr)
    report = inspect(mode, MODELS[target], expected)
    if Path("/factory.json").is_file():
        from compare import check_export

        report["settings"] = check_export(mode)
    return {**report, "diagnostics": warnings}


def execute(args, target):
    with Path("log").open("wb") as log:
        subprocess.run(
            args,
            check=True,
            timeout=25,
            stdin=subprocess.DEVNULL,
            env={"LC_ALL": "C", "HOME": "/tmp", "LD_LIBRARY_PATH": "/app/bin"},
            stdout=log,
            stderr=log,
        )
    lines = Path("log").read_text().splitlines()
    require(f"Current BambuStudio Version {VERSION}" in lines[0], "Wrong CLI")
    known = {
        "tree support default to organic support": "organic-support-default",
        "XDG_RUNTIME_DIR is invalid": "no-display",
        "glfw_callback] error_code 65544": "no-display",
        "glfwInit return error, code 65544": "no-display",
    }
    if target == "H3C":
        known["Invalid T command (T65535)"] = "invalid-T65535"
        known["only 1 filament colour,"] = "single-color"
        known["disable_wipe_tower_after_mapping: disable prime tower"] = (
            "tower-disabled"
        )
    warnings = set()
    for line in lines[1:]:
        (code,) = [code for message, code in known.items() if message in line]
        warnings.add(code)
    return sorted(warnings)


def run(mode):
    require(mode in ("single", "pair", "retarget"), "Unknown fixture")
    # CPU quota is not affinity. Keep all CLI threads on one permitted CPU;
    # the unrestricted pair also produced a different travel sequence.
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    for i in range(2 if mode == "pair" else 1):
        data = Path(f"box{i}.stl").read_bytes()
        require(digest(data) == BOXES[i], "Only the pinned synthetic box is allowed")
    if mode == "retarget":
        source = slice_plate("source")
        os.rename("plate.3mf", "source.3mf")
        for name in ("plate_1.gcode", "result.json", "export.json"):
            Path(name).unlink()
    report = slice_plate(mode)
    if mode == "retarget" and "settings" in source:
        report["sourceSettings"] = source["settings"]
    Path("report.json").write_text(json.dumps(report, allow_nan=False))


if __name__ == "__main__":
    run(*sys.argv[1:])
