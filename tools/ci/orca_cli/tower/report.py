"""Compare the ledge exports and keep processor-only warnings visible."""

import json
from pathlib import Path

from tools.ci.orca_cli.support import report as ledge


def processor_matches(name: str, warnings: list) -> bool:
    # GCodeProcessor::update_slice_warnings uses zero-based filament indices.
    expected = {
        "code": "1000C001",
        "level": 3,
        "message": "bed_temperature_too_high_than_filament",
        "params": ["0", "1"] if name == "dual" else ["0"],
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
    checks = (
        processor_matches(name, processor),
        processor_delivered(name, events),
        processor_delivered(name, repeated),
    )
    blockers = []
    if release["status"] != "match":
        blockers.append("release export or slice-status disagreement")
    if not all(checks):
        blockers.append("unexpected processor warnings or delivery")
    if processor or events["messages"] or repeated["messages"]:
        # The admitted CLI receipt has no processor channel. A matching raw
        # vector on the other paths does not prove full warning parity.
        blockers.append("processor warnings absent from CLI receipt")
    return {
        "status": "blocked" if blockers else "match",
        "blockers": blockers,
        "release": release,
        "processor": {
            "match": all(checks),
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
