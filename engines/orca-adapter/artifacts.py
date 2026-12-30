"""Only reviewed, complete adapter locks may enter the offline browser."""

import sys
from pathlib import Path

from qualification.comparisons import gate, provenance

HERE = Path("engines/orca-adapter")
FILES = ("catalog.json", "plate.mjs", "plate.wasm", "test.worker.js")


def read_lock(path):
    if not path.is_file():
        raise ValueError(f"missing reviewed adapter lock: {path}")
    pins = provenance.pins(path)
    if set(pins) != set(FILES) or len(path.read_text().splitlines()) != len(FILES):
        raise ValueError("incomplete or duplicate adapter lock")
    for digest in pins.values():
        gate.check_digest(digest)
    return pins


def reviewed(variant):
    control = read_lock(HERE / "artifacts.sha256")
    if variant == "segmented":
        return control
    if variant != "compact":
        raise ValueError("unknown plate variant")
    candidate = read_lock(HERE / "compact.sha256")
    if candidate["catalog.json"] != control["catalog.json"]:
        raise ValueError("changed compact catalog")
    if candidate["plate.wasm"] == control["plate.wasm"]:
        raise ValueError("compact lock reuses segmented worker")
    return candidate


if __name__ == "__main__":
    for name, digest in reviewed(sys.argv[1]).items():
        print(f"{digest}  {name}")
