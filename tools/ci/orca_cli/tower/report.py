"""Compare the ledge exports and keep processor-only warnings visible."""

import json
import re
from pathlib import Path

from tools.ci.orca_cli.support import report as ledge


def highest_bed(temperatures: list[str]) -> int:
    """The pinned U1 exports use integer S words; ignore nozzle commands."""
    bed = []
    for command in temperatures:
        opcode, *parameters = command.split()
        if opcode not in {"M140", "M190"}:
            continue
        if len(parameters) != 1 or not re.fullmatch("S[0-9]+", parameters[0]):
            raise ValueError(f"unexpected U1 bed command: {command}")
        bed.append(int(parameters[0][1:]))
    if not bed:
        raise ValueError("missing U1 bed commands")
    return max(bed)


def bed_trigger(settings: str, temperatures: list[str], by_tool: dict) -> dict:
    """Check the inputs to 1000C001, not a substitute for a CLI observation."""
    highest = highest_bed(temperatures)
    raw = json.loads(settings)["temperature_vitrification"]
    if not isinstance(raw, list) or not raw:
        raise ValueError("invalid vitrification temperatures")
    if not all(isinstance(v, str) and re.fullmatch("[0-9]+", v) for v in raw):
        raise ValueError("expected integer U1 vitrification temperatures")
    thresholds = [int(v) for v in raw]
    if by_tool.keys() != {f"T{i}" for i in range(len(thresholds))}:
        raise ValueError("expected a depositing tool for each U1 filament slot")
    return {
        "highestBedC": highest,
        "vitrificationC": thresholds,
        "affectedSlots": [str(i) for i, t in enumerate(thresholds) if 0 < t <= highest],
    }


def slots(name: str) -> list[str]:
    return ["0", "1"] if name == "dual" else ["0"]


def processor_matches(name: str, warnings: list) -> bool:
    # GCodeProcessor::update_slice_warnings uses zero-based filament indices.
    expected = {
        "code": "1000C001",
        "level": 3,
        "message": "bed_temperature_too_high_than_filament",
        "params": slots(name),
    }
    return warnings == [expected] and type(warnings[0]["level"]) is int


def channels(worker: dict) -> tuple[dict, dict]:
    """Account for every page event in order: statuses, then export checks."""
    messages = worker["messages"]
    if messages.keys() != {"status", "processor"}:
        raise ValueError("unexpected worker warning channels")
    status = messages["status"]
    events = worker["delivered"]
    if not isinstance(status, list) or not isinstance(events, list):
        raise TypeError("invalid status or delivered event sequence")
    status_run = worker | {"messages": status, "delivered": events[: len(status)]}
    processor = {"messages": messages["processor"], "delivered": events[len(status) :]}
    return status_run, processor


def processor_delivered(name: str, channel: dict) -> bool:
    messages = channel["messages"]
    return (
        processor_matches(name, messages)
        and channel["delivered"] == [{"processor": messages[0]}]
        and type(channel["delivered"][0]["processor"]["level"]) is int
    )


def compare_slice(
    name: str, cli: dict, native: dict, processor: list, runs: list
) -> dict:
    first, repeat = runs
    worker, events = channels(first)
    second, repeated = channels(repeat)
    release = ledge.compare_slice(name, cli, native, [worker, second])
    trigger = bed_trigger(
        cli["settings"], release["cli"]["temperatures"], release["byTool"]
    )
    checks = (
        processor_matches(name, processor),
        processor_delivered(name, events),
        processor_delivered(name, repeated),
    )
    blockers = []
    if release["status"] != "match":
        blockers.append("release export or slice-status disagreement")
    if trigger["affectedSlots"] != slots(name):
        blockers.append("release inputs do not explain the expected processor parameters")
    if not all(checks):
        blockers.append("unexpected processor warnings or delivery")
    # This release has no processor receipt, even if every capture is lost.
    blockers.append("processor warnings absent from CLI receipt")
    return {
        "status": "blocked",
        "blockers": blockers,
        "release": release,
        # The pinned native driver aborts before export on validate() warnings.
        # Neither the CLI nor the worker supplies a separate validation vector.
        "validation": {
            "native": "passed (warnings fatal)",
            "cli": None,
            "worker": None,
            "repeat": None,
        },
        "processor": {
            "match": all(checks),
            "trigger": trigger,
            "cli": None,
            "native": processor,
            "worker": events,
            "repeat": repeated,
        },
    }


def verified_inputs(root: Path) -> dict:
    ledge.check_files(root / "mesh", Path(ledge.__file__).with_name("mesh.sha256"))
    return ledge.verified_build(root / "tower", Path(__file__).parent)


def load(root: Path, name: str, workers: dict) -> dict:
    base = root / "tower/native" / name
    cli = json.loads((root / f"{name}.cli.json").read_bytes())
    processor = json.loads(base.with_suffix(".gcode.processor").read_bytes())
    return compare_slice(name, cli, ledge.native_result(base), processor, workers[name])


if __name__ == "__main__":
    raise SystemExit(ledge.run_report(__doc__, verified_inputs, load))
