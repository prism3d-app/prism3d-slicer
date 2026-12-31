"""Replay the reviewed AMD64 pair/nine controls. No release or parity claim."""

import json
import sys
from pathlib import Path

from engines.orca.inputs import verified
from qualification.comparisons import gate
from tools.ci.orca_cli import compare

from . import capacity, evidence, reference_build as build

PLATFORM = "linux/amd64"
RECIPE = "76d14dc8d1e12ef9373242a95d1593094a2d9886eafb3927bfc546b492181b1a"
LOCK = build.HERE / "reference-amd64.sha256"
OUTPUT_LIMIT = 160 * 1024**2
WARNING = b"1000C001\n"


def reviewed():
    pins = build.identities(LOCK)
    if pins[build.DRIVER] == capacity.NATIVE:
        raise ValueError("ARM64 reference cannot authorize AMD64")
    return pins[build.DRIVER]


def stage(root):
    executable = reviewed()
    build.stage(PLATFORM, root)
    dockerfile = root / "Dockerfile"
    verified(dockerfile, RECIPE)
    verified(root / "nine.stl", capacity.NINE)
    print(f"Appending locked AMD64 pair/nine replay for {executable}", file=sys.stderr)
    with dockerfile.open("ab") as stream:
        stream.write((build.HERE / "reference-check.Dockerfile").read_bytes())


def bounded(path, limit):
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if not 0 < len(data) <= limit:
        raise ValueError(f"{path.name}: unexpected size")
    return data


def plate(root, name, meshes, settings, expected_bytes, expected_digest):
    base = root / name
    raw = bounded(base.with_suffix(".json"), compare.LIMIT)
    if not isinstance(json.loads(raw), dict):
        raise ValueError(f"{name}: expected resolved settings")
    observed = {
        "settings": gate.sha(raw),
        "meshes": [gate.sha(bounded(base.with_suffix(ext), compare.LIMIT)) for ext in meshes],
    }
    gcode = base.with_suffix(".gcode")
    size = gcode.stat().st_size
    if not 0 < size <= OUTPUT_LIMIT:
        raise ValueError(f"{name}: out of bounds ({size} bytes)")
    observed.update(bytes=size, normalized=capacity.native_digest(gcode))
    warning = bounded(base.with_suffix(".gcode.warnings"), 1024)
    print(name, json.dumps(observed), file=sys.stderr)
    if warning != WARNING:
        raise ValueError(f"{name}: expected 1000C001 once, observed warning SHA-256 {gate.sha(warning)}")
    observed["warnings"] = [WARNING.decode().strip()]
    expected = {"meshes": list(meshes.values()), "bytes": expected_bytes, "normalized": expected_digest}
    if settings is not None:
        expected["settings"] = settings
    drift = [
        f"{key}: expected {value}, got {observed[key]}"
        for key, value in expected.items()
        if observed[key] != value
    ]
    if drift:
        raise ValueError(f"{name}: " + "; ".join(drift))
    observed["settingsVerified"] = settings is not None
    return observed


def controls():
    # The old two-slot CLI probe used Generic PLA twice. Do not treat its
    # settings as the PLA + High Speed pair or compare a capture to itself.
    boxes = {".stl": capacity.MESHES["original"], ".moved.stl": capacity.MESHES["moved"]}
    return {
        "pair": (boxes, None, 448_971, evidence.CONTROLS["pair"]),
        # The ARM64 comparison binds nine to original, which the release
        # matrix requires to match the single-slot CLI settings exactly.
        "nine": ({".stl": capacity.NINE}, compare.CLI, 149_460_362, capacity.NINE_OUTPUT),
    }


def report(root):
    executable = reviewed()
    if bounded(root / "identity.sha256", 4096) != LOCK.read_bytes():
        raise ValueError("wrong AMD64 build identities")
    result = {"status": "blocked", "platform": PLATFORM, "executable": executable}
    failures = []
    for name, expected in controls().items():
        try:
            result[name] = plate(root, name, *expected)
        except (OSError, ValueError) as error:
            failures.append(f"{name} reference: {error}")
    if failures:
        raise ValueError("\n".join(failures))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    action, path = sys.argv[1:]
    {"stage": stage, "report": report}[action](Path(path))
