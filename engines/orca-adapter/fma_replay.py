"""Compare the reverse AMD64 experiment to the original controls, not to itself."""

import json
import sys
from pathlib import Path

from engines.orca.inputs import verified

from . import capacity, contraction_replay as replay, contraction_results as results
from . import reference_check as reference
from .fma_build import MODES

HERE = reference.build.HERE
LOCK = HERE / "fma.sha256"
RECIPE = "b2457239a25dbd3750231b47f4b5d7bc5ae7d335d6395d5ff411ac185c7ced4b"
SCRIPT = "593b82338428decd9a5c4eaefd5cb927c2d992432a35bacd23b7e393af233986"
OBJECTS = "2a8c66232b5d6c3eee0df1a8419727a7a26c1f62f287bf8ecbd4bb786400c978"


def reviewed():
    return replay.reviewed_matrix(LOCK, tuple(f"fma/{mode}" for mode in MODES), "amd64")


def stage(root):
    dockerfile, _ = reference.stage_base(root, "amd64")
    verified(root / "nine.stl", capacity.NINE)
    reviewed()
    verified(HERE / "contraction.py", replay.SCRIPT)
    verified(HERE / "fma_build.py", SCRIPT)
    with dockerfile.open("ab") as stream:
        stream.write((HERE / "fma.Dockerfile").read_bytes())
    verified(dockerfile, RECIPE)
    with dockerfile.open("ab") as stream:
        stream.write((HERE / "fma-run.Dockerfile").read_bytes())


def prediction(mode, name, control):
    # #204 is a hypothesis, not permission to accept a different output.
    width, flow = MODES[mode]
    if name == "pair":
        return control if width == "fma" else results.AMD64[name]
    if width == flow:
        return control if width == "fma" else results.AMD64[name]
    return results.MIXED["10" if width == "fma" else "01"]


def report(root):
    pins = reviewed()
    if reference.bounded(root / "fma.sha256", 4096) != LOCK.read_bytes():
        raise ValueError("wrong FMA identities")
    baseline, failures = {}, []
    for mode in MODES:
        for name, (meshes, settings, size, digest) in reference.controls().items():
            actual, normalized, rows = replay.measure(root / mode, name, meshes, settings)
            output = (actual, normalized)
            if mode == "base":
                if output != results.AMD64[name]:
                    raise ValueError(f"unexpected AMD64 baseline for {name}")
                baseline[name] = rows
            record = {
                "mode": mode, "plate": name, "driver": pins[f"fma/{mode}"],
                "bytes": actual, "normalized": normalized,
                "matchesPrediction": output == prediction(mode, name, (size, digest)),
                "matchesControl": output == (size, digest),
                "vsBase": replay.compare_layers(rows, baseline[name]),
            }
            print("fma", json.dumps(record, sort_keys=True), file=sys.stderr)
            if not record["matchesControl"]:
                failures.append(f"{mode}/{name}")
    if failures:
        raise ValueError("full export mismatch: " + ", ".join(failures))


if __name__ == "__main__":
    action, path = sys.argv[1:]
    {"stage": stage, "report": report}[action](Path(path))
