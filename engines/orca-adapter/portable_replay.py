"""Compare the explicit rounding candidate to the unchanged pair/nine controls."""

import json
import sys
from pathlib import Path

from engines.orca.inputs import verified
from qualification.comparisons import provenance

from . import contraction_replay, fma_replay, reference_check as reference

HERE = reference.build.HERE
RECIPES = {
    "amd64": "4473ffd1d389cd6770140879591f7a40787019c6947d878da5276f8cf262e75a",
    "arm64": "83d92a405b53ee39301c6fd9cbf2121617b789282541502d62fa646d6db474af",
}
MANIFESTS = {
    "amd64": "876cbd14720fbc5d54885b1d54f445d59ce73eef96522f00725c79e73809fc01",
    "arm64": "694c9637d87b0dc0c557fd1619d8e79efbe4e23af93042c51279a2c453c8d213",
}
LOCKS = {arch: HERE / f"portable-{arch}.sha256" for arch in MANIFESTS}
SCRIPT = "afba2923cd43484729bcd1ebacb8dfc72620736d7e90ccd3fe3cba29c804d654"


def stage(root, arch):
    dockerfile, _ = reference.stage_base(root, arch)
    verified(LOCKS[arch], MANIFESTS[arch])
    verified(root / "nine.stl", reference.capacity.NINE)
    verified(HERE / "contraction.py", contraction_replay.SCRIPT)
    verified(HERE / "fma_build.py", fma_replay.SCRIPT)
    verified(HERE / "portable_build.py", SCRIPT)
    with dockerfile.open("ab") as stream:
        stream.write((HERE / "portable.Dockerfile").read_bytes())
    verified(dockerfile, RECIPES[arch])
    reference.append_run(dockerfile, "portable-check.Dockerfile")


def checked_driver(root, arch):
    if reference.bounded(root / "identity.sha256", 4096) != verified(LOCKS[arch], MANIFESTS[arch]):
        raise ValueError("wrong portable identities")
    return provenance.pins(LOCKS[arch])[reference.build.DRIVER]


def report(root, arch):
    result = {
        "status": "blocked", "variant": "portable", "platform": f"linux/{arch}",
        "executable": checked_driver(root, arch),
    }
    result.update(reference.compare_plates(root, "portable"))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    action, path, arch = sys.argv[1:]
    {"stage": stage, "report": report}[action](Path(path), arch)
