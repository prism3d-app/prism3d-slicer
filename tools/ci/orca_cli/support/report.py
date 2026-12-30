"""Strict U1 ledge comparison. A warning match is not permission to print."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from dataclasses import asdict
from decimal import Decimal
from itertools import zip_longest
from pathlib import Path

from tools.ci import compare_orca_u1 as u1
from tools.ci.orca_cli import compare
from tools.ci.orca_cli.candidate.report import normalized, summary

# Raw settings, then entire release export with just its generator time replaced.
RELEASE = {
    "unsupported": (
        compare.CLI,
        "cee667c0d83a888af5660815dd033c46a58d7beb596d13c363c7775b207ae84a",
    ),
    "tree": (
        "fb11f2e805f9f2cca3a8df9d4bd3a9faa94ab6324367b05931694dc098adf87b",
        "ebbeb3aa4ebb812fde60641966b40de9956ee245f2735083e582f5f2a00db8bf",
    ),
    "supported": (
        "3deae63871ab634d1671f9ee751b38c8ceffe9e3fda0f76b13bbe6bcae24a1fc",
        "4b986a2e7315d75611621d87df7fd8e85db915800ff46a7fb62a4f20ea4d3790",
    ),
    "dual": (
        "2ce61a780a97eda7da8bfe13cd179632cdfc9fee78088f4512ac60dba685ef84",
        "461fdc69fd02e3b85cac05a384cfa541c437aadc1d2065063892086b2c79c5c9",
    ),
}
CANTILEVER = (
    "It seems object box.stl has a floating cantilever. "
    "Please re-orient the object or enable support generation."
)


def checked_plate(receipt: dict) -> dict:
    (plate,) = receipt["sliced_plates"]
    ids = (
        receipt["return_code"],
        receipt["plate_index"],
        plate["id"],
        plate["triangle_count"],
    )
    if any(type(n) is not int for n in ids) or ids != (0, 1, 1, 20):
        raise ValueError("unexpected CLI slice or fixture")
    if receipt["strict_mode"] is not False or receipt["error_string"] != "Success.":
        raise ValueError("expected successful non-strict slice")
    return plate


def check_receipt(name: str, receipt: dict) -> None:
    plate = checked_plate(receipt)
    # Linux record_exit_reson at the pinned revision. Don't silently discard
    # a new channel (e.g. a processor vector) and report it as unobserved.
    extra = receipt.keys() - {
        "downward_compatible_machine", "upward_compatible_machine",
        "plate_index", "return_code", "error_string", "prepare_time",
        "export_time", "layer_height", "wall_loops", "sparse_infill_density",
        "sliced_count", "sliced_plates", "warnings", "strict_mode",
    }
    extra_plate = plate.keys() - {
        "id", "sliced_time", "sliced_time_with_cache", "triangle_count", "warning_message",
    }
    if extra or extra_plate:
        raise ValueError(f"unrecognized CLI receipt fields: {sorted(extra | extra_plate)}")
    expected = []
    message = ""
    if name == "unsupported":
        message = CANTILEVER
        expected = [
            {"class": "slicing_warning_non_critical", "plate_id": 1, "text": message}
        ]
    if receipt["warnings"] != expected or plate["warning_message"] != message:
        raise ValueError("unexpected CLI warning channels")
    if expected and type(receipt["warnings"][0]["plate_id"]) is not int:
        raise ValueError("invalid CLI warning plate")


def verified_release(name: str, cli: dict) -> tuple[list[str], dict]:
    receipt = json.loads(cli["receipt"])
    check_receipt(name, receipt)
    settings, export = RELEASE[name]
    lines = normalized(cli["gcode"])
    if (
        hashlib.sha256(cli["settings"].encode()).hexdigest() != settings
        or u1.digest(lines) != export
    ):
        raise ValueError("unexpected CLI settings or G-code")
    return lines, receipt


def check_layer(name: str, layer: u1.Layer, index: int, count: int) -> None:
    # With a tower the layers synchronize and each change adds another E reset.
    stats = f"SET_PRINT_STATS_INFO TOTAL_LAYER={count} CURRENT_LAYER={index}"
    resets = 2 if name == "dual" and index <= 10 else 1
    commands = layer.texts()
    if commands.count(stats) != 1 or commands.count("G92 E0") != resets:
        raise ValueError(f"unexpected stats or reset on layer {index}")
    if not layer.height or not any(move.deposits() for move in layer.moves):
        raise ValueError(f"missing height or deposition on layer {index}")


def plan(name: str, lines: list[str]) -> u1.Plan:
    # Normal supports add independent Zs. Keep the stock box grammar separate.
    parsed = u1.Plan([], [], [], u1.effective_config(lines))
    u1.read_commands(parsed, lines)
    count = 19 if name == "supported" else 15
    if len(parsed.layers) != count:
        raise ValueError("unexpected ledge layer count")
    feed = Decimal(0)
    for index, layer in enumerate(parsed.layers, 1):
        feed = layer.read_moves(feed)
        check_layer(name, layer, index, count)
    return parsed


def deposits(parsed: u1.Plan) -> dict[str, Counter]:
    """Require actual positive E with XY words; don't count tags or tool selects."""
    roles = {
        move.command.index: move.command.role
        for layer in parsed.layers
        for move in layer.moves
        if move.deposits()
    }
    tool = ""
    counts = defaultdict(Counter)
    for command in parsed.commands:
        if command.text.startswith("T") and command.text[1:].isdigit():
            tool = command.text
        if command.index in roles:
            counts[tool][roles[command.index]] += 1
    return counts


def worker_warnings(name: str, worker: dict) -> bool:
    messages = []
    if name == "unsupported":
        messages = [
            {"kind": "need_support_on", "message": CANTILEVER, "objects": ["box.stl"]}
        ]
    return (
        worker["log"] == []
        and type(worker["warnings"]) is int
        and worker["warnings"] == len(messages)
        and worker["messages"] == messages
        and worker["delivered"] == messages
    )


def native_warnings(name: str, statuses: list) -> bool:
    if name != "unsupported":
        return statuses == []
    return (
        len(statuses) == 1
        and statuses[0].keys() == {"text", "needSupport", "nonCritical", "object"}
        and statuses[0]["text"] == CANTILEVER
        and all(
            statuses[0][field] is True
            for field in ("needSupport", "nonCritical", "object")
        )
    )


def differences(reference: u1.Plan, other: u1.Plan) -> list[dict]:
    changed = []
    for left, right in zip_longest(reference.commands, other.commands):
        if left != right:
            changed.append(
                {
                    "cli": asdict(left) if left else None,
                    "observed": asdict(right) if right else None,
                }
            )
            if len(changed) == 10:
                break
    return changed


def compare_slice(name: str, cli: dict, native: dict, runs: list) -> dict:
    reference, receipt = verified_release(name, cli)
    parsed = plan(name, reference)
    first, repeat = runs

    def check(result: dict, warnings_equal: bool) -> dict:
        lines = normalized(result["gcode"])
        other = plan(name, lines)
        settings_equal = cli["settings"] == result["settings"]
        layers, _ = u1.layer_changes(parsed, other)
        return {
            "match": settings_equal and warnings_equal and lines == reference,
            "settingsEqual": settings_equal,
            "effectiveEqual": parsed.effective == other.effective,
            "warningsEqual": warnings_equal,
            "warnings": {
                k: v for k, v in result.items() if k not in ("gcode", "settings")
            },
            "summary": summary(lines, other),
            "byTool": deposits(other),
            "layers": layers,
            "firstTenCommandDifferences": differences(parsed, other),
        }

    results = {
        "native": check(native, native_warnings(name, native["statuses"])),
        "worker": check(first, worker_warnings(name, first)),
        "repeat": check(repeat, worker_warnings(name, repeat)),
    }
    return {
        "status": "match" if all(r["match"] for r in results.values()) else "blocked",
        "fixture": name,
        "rawRepeatEqual": first["gcode"] == repeat["gcode"],
        "normalizedRepeatEqual": normalized(first["gcode"])
        == normalized(repeat["gcode"]),
        "cli": summary(reference, parsed),
        "byTool": deposits(parsed),
        "warnings": receipt["warnings"],
        "plateWarning": receipt["sliced_plates"][0]["warning_message"],
        **results,
    }


def check_files(directory: Path, lock: Path) -> None:
    for row in lock.read_text().splitlines():
        expected, file = row.split()
        if hashlib.sha256((directory / file).read_bytes()).hexdigest() != expected:
            raise ValueError(f"unexpected {file}")


def verified_build(root: Path, locks: Path) -> dict:
    check_files(root, locks / "worker.sha256")
    if (root / "native/native.sha256").read_bytes() != (
        locks / "native.sha256"
    ).read_bytes():
        raise ValueError("unexpected native build")
    workers = json.loads((root / "support.json").read_bytes())
    if workers["chromium"] != "161.0.8219.4":
        raise ValueError("unexpected Chromium version")
    return workers


def verified_inputs(root: Path) -> dict:
    check_files(root / "mesh", Path(__file__).with_name("mesh.sha256"))
    return verified_build(root, Path(__file__).parent)


def native_result(base: Path) -> dict:
    return {
        "gcode": base.with_suffix(".gcode").read_bytes().decode(),
        "settings": base.with_suffix(".json").read_bytes().decode(),
        "statuses": json.loads(base.with_suffix(".gcode.warnings").read_bytes()),
    }


def load(root: Path, name: str, workers: dict) -> dict:
    native = native_result(root / "native" / name)
    cli = json.loads((root / f"{name}.cli.json").read_bytes())
    return compare_slice(name, cli, native, workers[name])


def run_report(description, verify, compare_fixture) -> int:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("directory", type=Path)
    parser.add_argument("fixture", choices=RELEASE)
    args = parser.parse_args()
    try:
        result = compare_fixture(args.directory, args.fixture, verify(args.directory))
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        IndexError,
    ) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2, allow_nan=False))
    return int(result["status"] == "blocked")


def main() -> int:
    return run_report(__doc__, verified_inputs, load)


if __name__ == "__main__":
    raise SystemExit(main())
