"""Decoder for the four pinned stock U1 fixtures, not arbitrary firmware G-code."""

from collections import Counter
from decimal import Decimal

from tools.ci import compare_orca_u1 as u1
from tools.ci.compare_orca_u1_candidate.evidence import normalized
from tools.ci.orca_cli.candidate.report import plan, summary

from .gate import Inspection

FEATURES = (
    "Inner wall",
    "Outer wall",
    "Sparse infill",
    "Internal solid infill",
    "Internal Bridge",
)
CONFIG = {
    "printer_model": "Snapmaker U1",
    "printer_settings_id": "Snapmaker U1 (0.4 nozzle)",
    "print_settings_id": "0.20 Standard @Snapmaker U1 (0.4 nozzle)",
    "filament_settings_id": '"Generic PLA @U1 0.4 nozzle"',
    "nozzle_diameter": "0.4,0.4,0.4,0.4",
    "curr_bed_type": "Textured PEI Plate",
    "textured_plate_temp": "55",
    "nozzle_temperature": "220",
    "filament_map": "1",
    "enable_support": "0",
    "enable_prime_tower": "0",
    "sparse_infill_density": "15%",
    "wall_loops": "2",
    "filament_type": "PLA",
    "use_relative_e_distances": "1",
}


def check_config(lines: list[str]) -> None:
    block = lines[
        lines.index("; CONFIG_BLOCK_START") + 1 : lines.index("; CONFIG_BLOCK_END")
    ]
    for key, expected in CONFIG.items():
        prefix = f"; {key} = "
        if [s[len(prefix) :] for s in block if s.startswith(prefix)] != [expected]:
            raise ValueError(f"unexpected effective {key}")


def bounds(name: str, deposits: list[u1.Move]) -> dict:
    # Actual positive-E endpoints, not an object's self-reported bounding box.
    x = 63 if name == "moved" else 33
    width, depth = (10, 8) if name in u1.NATIVE else (20, 20)
    inset = Decimal("0.21")  # nominal 0.42 mm external perimeter, centreline
    extents = []
    for axis, start, span in ((0, x, width), (1, 27, depth)):
        values = [m.xyz[axis] for m in deposits]
        if None in values or (min(values), max(values)) != (
            start + inset,
            start + span - inset,
        ):
            raise ValueError(f"wrong deposition envelope for {name}")
        extents.append([str(min(values)), str(max(values))])
    return {"modelMm": [width, depth, 3], "depositedXYmm": extents}


def decode(name: str, data: bytes) -> Inspection:
    lines = normalized(data.decode())
    parsed = plan(lines)
    check_config(lines)
    stats = summary(lines, parsed)
    if stats["tools"] != ["T0"] * 3 or "M190 S55" not in stats["temperatures"]:
        raise ValueError("unexpected tool or bed commands")
    heights = [s[3:] for s in lines if s.startswith(";Z:")]
    if heights != [str(Decimal("0.25") + i * Decimal("0.20")) for i in range(15)]:
        raise ValueError("unexpected deposition layers")
    moves = [m for layer in parsed.layers for m in layer.moves]
    deposits = [m for m in moves if m.deposits()]
    roles = Counter(m.command.role for m in deposits)
    if any("support" in role.lower() for role in roles):
        raise ValueError("support deposition on a support-free plate")
    stats["dimensions"] = {**bounds(name, deposits), "zMm": heights}
    stats["deposition"] = {
        "roles": dict(roles),
        "supportMoves": 0,
        "relativeDepositE": str(sum(m.extrusion for m in deposits)),
        "filamentMap": CONFIG["filament_map"],
    }
    stats["speeds"] = {
        "minFeed": str(min(m.feed for m in moves)),
        "maxFeed": str(max(m.feed for m in moves)),
    }
    return Inspection(
        "\n".join(lines).encode(), parsed.effective, tuple(sorted(roles)), stats
    )


def difference(native: bytes, browser: bytes) -> dict:
    left = plan(normalized(native.decode()))
    right = plan(normalized(browser.decode()))
    layers, path = u1.layer_changes(left, right)
    return {"first": u1.first_command(left, right), "firstPath": path, "layers": layers}
