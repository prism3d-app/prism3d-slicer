"""Construct only the fixed U1 inputs and expected AppImage inventory."""

import hashlib
import json
import struct
import sys
from pathlib import Path

from . import baseline, inputs

ELF = "5edc30849e061c185f51db44e68723da39a00f9c1c87565b4cc645ba57ae10de"
RESOURCES = {
    "resources/profiles/BBL/cli_config.json",
    "resources/info/filament_info.json",
    "resources/info/nozzle_info.json",
}
PRESETS = {
    "machine": baseline.MACHINE,
    "process": f"0.20mm Standard @{baseline.MACHINE}",
    "filament": baseline.PLA,
}


def box(dx: int = 0) -> bytes:
    """Same binary STL as original.stl, without running a stock engine."""
    vertices = [
        (x + dx, y, z)
        for z in (0, 3)
        for x, y in ((33, 27), (43, 27), (43, 35), (33, 35))
    ]
    faces = [
        (0, 3, 2, 1),
        (4, 5, 6, 7),
        (0, 1, 5, 4),
        (1, 2, 6, 5),
        (2, 3, 7, 6),
        (3, 0, 4, 7),
    ]
    data = bytearray(struct.pack("<80xI", 12))
    for a, b, c, d in faces:
        for i, j, k in ((a, b, c), (a, c, d)):
            data.extend(
                struct.pack("<12x9f2x", *vertices[i], *vertices[j], *vertices[k])
            )
    return bytes(data)


def prepare(root: Path) -> None:
    pins = inputs.manifest("snapmaker-orca/u1.sha256")
    files = inputs.presets(
        inputs.members(root, "profiles.tgz", inputs.PROFILES, set(pins)), pins
    )
    resources = inputs.members(root, "snap.tgz", inputs.SNAP, RESOURCES)
    inventory = {
        "bin/snapmaker-orca": ELF,
        **{path: hashlib.sha256(data).hexdigest() for path, data in resources.items()},
        **{f"resources/profiles/{path}": digest for path, digest in pins.items()},
    }
    (root / "release.sha256").write_text(
        "".join(f"{digest}  {path}\n" for path, digest in sorted(inventory.items()))
    )
    mesh = box()
    selection = baseline.selection(files, PRESETS["process"], mesh)
    records = baseline.indexed(files)
    dest = root / "in"
    dest.mkdir()
    (dest / "original.stl").write_bytes(mesh)
    (root / "moved.stl").write_bytes(box(30))
    (dest / "selection.json").write_text(json.dumps(selection, sort_keys=True))
    for kind, name in PRESETS.items():
        preset = baseline.overlay(records, kind, name)
        (dest / f"{kind}.json").write_text(json.dumps(preset, sort_keys=True))


if __name__ == "__main__":
    prepare(Path(sys.argv[1]))
