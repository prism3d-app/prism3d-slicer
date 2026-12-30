"""Compare a fresh source CLI project, retaining the full_config controls."""

import json
import sys
from pathlib import Path

from . import capture, factory, pipeline


def check_export(data: bytes, release: bytes) -> dict:
    if data != release:
        keys = factory.changed(json.loads(data), json.loads(release))
        raise ValueError(f"source/CLI project bytes differ; changed keys: {keys}")
    return json.loads(data)


def compare(project: dict, release: bytes, plates: dict[str, bytes]) -> dict:
    source = check_export(project["project.json"].encode(), release)
    hashes = {}
    for name, cli in plates.items():
        reference = capture.output(cli)
        pipeline.check_stages(
            json.loads(project[name + ".json"]),
            json.loads(project[name + ".applied.json"]),
            source,
            reference,
        )
        actual = capture.output(project[name + ".gcode"].encode())
        if actual != reference:
            raise ValueError(
                f"{name} CLI project G-code differs: {factory.changed(actual, reference)}"
            )
        hashes[name] = actual["normalizedSha256"]
    return {"keys": len(source), "normalizedSha256": hashes}


if __name__ == "__main__":
    bundle = json.load(sys.stdin)
    control, plates = pipeline.replay(bundle)
    release = Path("/tmp/factory/export.json").read_bytes()
    result = compare(bundle["project"], release, plates)
    print(
        f"U1 CLI project: identical export and date-normalized G-code {result}; "
        "source warning 1000C001, CLI plate warning empty (no-go)",
        file=sys.stderr,
    )
    print(json.dumps(control, indent=2, sort_keys=True))
