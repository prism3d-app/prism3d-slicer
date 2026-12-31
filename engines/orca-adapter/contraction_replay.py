"""Compare all eight ARM64 interventions to the unchanged pair/nine controls."""

import json
import sys
from pathlib import Path

from engines.orca.inputs import verified
from qualification.comparisons import gate, provenance

from . import capacity, reference_check as reference, stream_trace
from .contraction import MODES

HERE = reference.build.HERE
LOCK = HERE / "contraction.sha256"
LAYERS = {"pair": 15, "nine": 700}
RECIPE = "9835e91bb0e7f788e6c6cfb9b5e3b060ac491f33b2162751753e026b2679c9f0"
SCRIPT = "9df7f92a524675c80ad7e4d1ab2fdcad6d86bd2889e910e101dd80495e963a6b"
OBJECTS = "1f20673d343b48e3ea0eccbb30b3e9953d6fa6541becd4796fe64dd26851194f"


def reviewed_matrix(lock, names, arch):
    pins = provenance.pins(lock)
    if tuple(pins) != names or len(set(pins.values())) != len(names):
        raise ValueError("incomplete contraction matrix")
    for digest in pins.values():
        gate.check_digest(digest)
    if lock.read_bytes() != "".join(f"{pins[name]}  {name}\n" for name in names).encode():
        raise ValueError("noncanonical contraction matrix")
    if pins[names[0]] != reference.reviewed(arch):
        raise ValueError("changed original driver")
    return pins


def reviewed():
    return reviewed_matrix(LOCK, tuple(f"matrix/{mode}" for mode in MODES), "arm64")


def stage(root):
    dockerfile, _ = reference.stage_base(root, "arm64")
    verified(root / "nine.stl", capacity.NINE)
    reviewed()
    verified(HERE / "contraction.py", SCRIPT)
    with dockerfile.open("ab") as stream:
        stream.write((HERE / "contraction.Dockerfile").read_bytes())
    verified(dockerfile, RECIPE)
    with dockerfile.open("ab") as stream:
        stream.write((HERE / "contraction-run.Dockerfile").read_bytes())


def compare_layers(rows, original):
    first, changed = {}, {}
    for key in ("count", "commands", "xy", "extrusion"):
        differences = [r["layer"] for r, ref in zip(rows, original, strict=True) if r[key] != ref[key]]
        first[key] = differences[0] if differences else None
        changed[key] = len(differences)
    return {"first": first, "changed": changed}


def measure(root, name, meshes, settings):
    gcode = root / f"{name}.gcode"
    size = gcode.stat().st_size
    if not 0 < size <= reference.OUTPUT_LIMIT:
        raise ValueError("invalid matrix export size")
    digest = capacity.native(root, name, settings, meshes)
    rows = stream_trace.summaries(gcode, name)
    if len(rows) != LAYERS[name] + 1:
        raise ValueError("incomplete matrix export")
    return size, digest, rows


def baseline(original, mode, name, rows, match):
    if mode == "111":
        if not match:
            raise ValueError(f"unexpected original {name} export")
        original[name] = rows
    return original[name]


def report(root):
    pins = reviewed()
    if reference.bounded(root / "matrix.sha256", 4096) != LOCK.read_bytes():
        raise ValueError("wrong contraction identities")
    original, failures = {}, []
    for mode in MODES:
        for name, (meshes, settings, size, digest) in reference.controls().items():
            actual, normalized, rows = measure(root / mode, name, meshes, settings)
            match = (actual, normalized) == (size, digest)
            control = baseline(original, mode, name, rows, match)
            record = {
                "mode": mode, "plate": name, "driver": pins[f"matrix/{mode}"],
                "bytes": actual, "normalized": normalized, "matchesControl": match,
                **compare_layers(rows, control),
            }
            print("contraction", json.dumps(record, sort_keys=True), file=sys.stderr)
            if not match:
                failures.append(f"{mode}/{name}")
    if failures:
        raise ValueError("full export mismatch: " + ", ".join(failures))


if __name__ == "__main__":
    action, path = sys.argv[1:]
    {"stage": stage, "report": report}[action](Path(path))
