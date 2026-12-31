"""Replay the reviewed native pair/nine controls. No release or parity claim."""

import json
import sys
from pathlib import Path

from engines.orca.inputs import verified
from qualification.comparisons import gate
from tools.ci.orca_cli import compare

from . import capacity, evidence, pair_trace, reference_build as build, stream_trace

RECIPES = {
    "amd64": "76d14dc8d1e12ef9373242a95d1593094a2d9886eafb3927bfc546b492181b1a",
    "arm64": "5151c1bd9e70da2c08e144cde659a14ab910916c475c980ff57520a660e69c1b",
}
LOCKS = {arch: build.HERE / f"reference-{arch}.sha256" for arch in RECIPES}
OUTPUT_LIMIT = 160 * 1024**2
WARNING = b"1000C001\n"
# #192 packed SDK, job 163695768984: PLA + High Speed, not two Generic PLA slots.
PAIR_SETTINGS = "88118feddf784ccf0bb1ba1acb9f4d37a14839778cace2032cae67b432d7f719"


def reviewed(arch):
    pins = build.identities(LOCKS[arch])
    if (arch == "arm64") != (pins[build.DRIVER] == capacity.NATIVE):
        raise ValueError("wrong native reference architecture")
    return pins[build.DRIVER]


def stage_base(root, arch):
    executable = reviewed(arch)
    build.stage(f"linux/{arch}", root)
    dockerfile = root / "Dockerfile"
    verified(dockerfile, RECIPES[arch])
    return dockerfile, executable


def stage(root, arch):
    dockerfile, executable = stage_base(root, arch)
    verified(root / "nine.stl", capacity.NINE)
    print(f"Appending locked {arch} pair/nine replay for {executable}", file=sys.stderr)
    append_run(dockerfile, "reference-check.Dockerfile")


def append_run(dockerfile, header):
    with dockerfile.open("ab") as stream:
        stream.write((build.HERE / header).read_bytes())
        stream.write((build.HERE / "plate-run.Dockerfile").read_bytes())


def bounded(path, limit):
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if not 0 < len(data) <= limit:
        raise ValueError(f"{path.name}: unexpected size")
    return data


def observe_plate(root, name, meshes, settings):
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
    check_fields(name, observed, meshes=list(meshes.values()), settings=settings)
    observed["settingsVerified"] = True
    return observed


def plate(root, name, meshes, settings, expected_bytes, expected_digest, *, motion=None):
    observed = observe_plate(root, name, meshes, settings)
    if motion is not None:
        print("motion", name, json.dumps(motion[name], sort_keys=True), file=sys.stderr)
    if name == "pair":
        counts = pair_trace.summarize(bounded(root / "pair.trace", 256 * 1024))
        print("pair trace", json.dumps(counts, sort_keys=True), file=sys.stderr)
    stream_trace.emit(root / f"{name}.gcode", name, sys.stderr)
    check_fields(name, observed, bytes=expected_bytes, normalized=expected_digest)
    return observed


def check_fields(name, observed, **expected):
    drift = [
        f"{key}: expected {value}, got {observed[key]}"
        for key, value in expected.items()
        if observed[key] != value
    ]
    if drift:
        raise ValueError(f"{name}: " + "; ".join(drift))


def controls():
    boxes = {".stl": capacity.MESHES["original"], ".moved.stl": capacity.MESHES["moved"]}
    return {
        "pair": (boxes, PAIR_SETTINGS, 448_971, evidence.CONTROLS["pair"]),
        # The ARM64 comparison binds nine to original, which the release
        # matrix requires to match the single-slot CLI settings exactly.
        "nine": ({".stl": capacity.NINE}, compare.CLI, 149_460_362, capacity.NINE_OUTPUT),
    }


def compare_plates(root, variant, *, motion=None):
    result = {}
    failures = []
    for name, expected in controls().items():
        try:
            result[name] = plate(root, name, *expected, motion=motion)
        except (OSError, ValueError) as error:
            failures.append(f"{name} {variant}: {error}")
    if failures:
        raise ValueError("\n".join(failures))
    return result


def checked_driver(root, arch):
    executable = reviewed(arch)
    if bounded(root / "identity.sha256", 4096) != LOCKS[arch].read_bytes():
        raise ValueError("wrong native build identities")
    return executable


def report(root, arch, *, motion=None):
    executable = checked_driver(root, arch)
    result = {"status": "blocked", "platform": f"linux/{arch}", "executable": executable}
    result.update(compare_plates(root, "reference", motion=motion))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    action, path, arch = sys.argv[1:]
    {"base": stage_base, "stage": stage, "report": report}[action](Path(path), arch)
