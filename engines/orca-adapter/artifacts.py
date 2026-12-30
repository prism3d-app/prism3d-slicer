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


def section_lock(*controls):
    sections = read_lock(HERE / "sections.sha256")
    for control in controls:
        changed = {name for name in FILES if sections[name] != control[name]}
        if changed != {"plate.mjs", "plate.wasm", "test.worker.js"}:
            raise ValueError("sections must retain only the control catalog")
    return sections


def reviewed(variant):
    control = read_lock(HERE / "artifacts.sha256")
    if variant == "segmented":
        return control
    if variant not in ("compact", "extent", "sections"):
        raise ValueError("unknown plate variant")
    candidate = read_lock(HERE / "compact.sha256")
    if candidate["catalog.json"] != control["catalog.json"]:
        raise ValueError("changed compact catalog")
    if candidate["plate.wasm"] == control["plate.wasm"]:
        raise ValueError("compact lock reuses segmented worker")
    if variant == "compact":
        return candidate
    extent = read_lock(HERE / "extent.sha256")
    changed = {name for name in FILES if extent[name] != candidate[name]}
    if changed != {"test.worker.js"}:
        raise ValueError("extent must change only the compact worker")
    if variant == "sections":
        return section_lock(control, candidate, extent)
    return extent


if __name__ == "__main__":
    for name, digest in reviewed(sys.argv[1]).items():
        print(f"{digest}  {name}")
