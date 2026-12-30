"""Compare a captured ARM64 release slice with the initialized worker, not #64."""

import argparse
import hashlib
import json
from pathlib import Path

from tools.ci import compare_orca_u1 as u1
from tools.ci.compare_orca_u1_candidate.evidence import normalized
from tools.ci.orca_cli import compare

# Entire independent CLI exports, normalizing only the generator timestamp.
RELEASE = {
    "original": "2e1f25cfd728faabcbf0d78de5541e6aa376d5be0e645987f6b2b24237740353",
    "moved": "361d06ca320e8d18f713320d456e2bed4d7cf64ea3bc46f1aab06dfa5d0241ce",
    "south": "c91552b825c359fb7b00500e3215f6aa9cfe58192e80c1683961a97ca38d6d87",
    "west": "2c0b4d9f8a69d0521298c03765a86e6b09e12f2969478f6b686cc63df7264d66",
}


def check_receipt(receipt: dict, triangles: int) -> None:
    # Match the Linux CLI's result.json channels, not stdout or stderr.
    (plate,) = receipt["sliced_plates"]
    actual = (
        receipt["return_code"],
        receipt["plate_index"],
        plate["id"],
        plate["triangle_count"],
    )
    if any(type(n) is not int for n in actual) or actual != (0, 1, 1, triangles):
        raise ValueError("unexpected CLI slice or fixture")
    if receipt["warnings"] != [] or plate["warning_message"] != "":
        raise ValueError("CLI reported warnings")


def plan(lines: list[str]) -> u1.Plan:
    parsed = u1.Plan([], [], [], u1.effective_config(lines))
    u1.read_commands(parsed, lines)
    u1.read_layers(parsed.layers)
    return parsed


def summary(lines: list[str], parsed: u1.Plan) -> dict:
    moves = [move for layer in parsed.layers for move in layer.moves]
    return {
        **parsed.identity(),
        "export": u1.digest(lines),
        "commandCount": len(parsed.commands),
        "deposits": sum(move.deposits() for move in moves),
        "travel": sum(
            not move.extrusion and any(axis is not None for axis in move.xyz)
            for move in moves
        ),
        "wipes": lines.count(";WIPE_START"),
        "tools": [
            c.text for c in parsed.commands if c.text[0] == "T" and c.text[1:].isdigit()
        ],
        "temperatures": [
            c.text
            for c in parsed.commands
            if c.text.split()[0] in {"M104", "M109", "M140", "M190"}
        ],
        "estimates": [
            line
            for line in lines
            if line.startswith(("; filament used [", "; estimated "))
        ],
    }


def verified_release(name: str, cli: dict) -> list[str]:
    check_receipt(json.loads(cli["receipt"]), 12 if name in u1.NATIVE else 28)
    if hashlib.sha256(cli["settings"].encode()).hexdigest() != compare.CLI:
        raise ValueError("unexpected CLI settings")
    reference = normalized(cli["gcode"])
    if u1.digest(reference) != RELEASE[name]:
        raise ValueError("unexpected CLI G-code")
    return reference


def compare_slice(name: str, cli: dict, worker: dict) -> dict:
    reference = verified_release(name, cli)
    candidate = normalized(worker["gcode"])
    native, wasm = plan(reference), plan(candidate)
    layers, path = u1.layer_changes(native, wasm)
    settings_equal = worker["settings"] == cli["settings"]
    quiet = (
        type(worker["warnings"]) is int
        and worker["warnings"] == 0
        and worker["log"] == []
    )
    return {
        "status": "match"
        if settings_equal and quiet and reference == candidate
        else "blocked",
        "settingsEqual": settings_equal,
        "effectiveEqual": native.effective == wasm.effective,
        "quiet": quiet,
        "cli": summary(reference, native),
        "wasm": summary(candidate, wasm),
        "first": u1.first_command(native, wasm),
        "firstPath": path,
        "layers": layers,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("fixture", choices=RELEASE)
    variant = parser.add_mutually_exclusive_group()
    variant.add_argument(
        "--fused",
        action="store_const",
        dest="worker",
        const="fused.json",
        help="compare the fused-width worker",
    )
    variant.add_argument(
        "--channel",
        action="store_const",
        dest="worker",
        const="geometry.json",
        help="compare the spacing and intersection worker",
    )
    parser.set_defaults(worker="worker.json")
    args = parser.parse_args()
    try:
        cli = json.loads((args.directory / f"{args.fixture}.cli.json").read_bytes())
        workers = json.loads((args.directory / args.worker).read_bytes())
        result = compare_slice(args.fixture, cli, workers["candidate"][args.fixture])
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2, allow_nan=False))
    return int(result["status"] == "blocked")


if __name__ == "__main__":
    raise SystemExit(main())
