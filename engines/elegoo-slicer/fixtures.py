"""Closed inputs for the two ELEGOO CLI experiments, not a general preset resolver."""

import hashlib
import json
import struct
import sys
from pathlib import Path

MODELS = {"ECC": "Elegoo Centauri Carbon", "ECC2": "Elegoo Centauri Carbon 2"}
BEDS = {"textured": "Textured PEI Plate", "cool": "Cool Plate"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def box(x, width=8):
    """Box or narrow rib, lower corner (x, 124, 0); binary STL."""
    vertices = [
        (x + a, 124 + b, z)
        for z in (0, 1)
        for a, b in ((0, 0), (width, 0), (width, 8), (0, 8))
    ]
    faces = [
        (3, 2, 1, 0),
        (4, 5, 6, 7),
        (0, 1, 5, 4),
        (1, 2, 6, 5),
        (2, 3, 7, 6),
        (3, 0, 4, 7),
    ]
    data = bytearray(struct.pack("<80sI", b"Prism3D", 12))
    for a, b, c, d in faces:
        for i, j, k in ((a, b, c), (a, c, d)):
            data.extend(
                struct.pack(
                    "<3f9fH", 0, 0, 0, *vertices[i], *vertices[j], *vertices[k], 0
                )
            )
    return bytes(data)


def rib(target):
    """Replace only black with a 1.25 mm rib. White remains 8 mm wide."""
    data = box({"ECC": 124, "ECC2": 116}[target], 1.25)
    expected = {
        "ECC": "d77007b8fe2840a3eeada66c81baf725d05a1990d80e46b5d9f3833b66ebdb1f",
        "ECC2": "247bdc1fe66059100cb1ae0749039e64af1d6198c65ed09bac4202428b2bd796",
    }
    if digest(data) != expected[target]:
        raise ValueError("changed rib mesh")
    return data


def resolve(root, catalog, kind, name, pins):
    chain = {}
    while name:
        if name in chain:
            raise ValueError("cyclic inheritance")
        (entry,) = [e for e in catalog[kind + "_list"] if e["name"] == name]
        path = "profiles/Elegoo/" + entry["sub_path"]
        data = (root / path).read_bytes()
        pins[path] = digest(data)
        item = json.loads(data)
        if (item["type"], item["name"]) != (kind, name):
            raise ValueError(path)
        chain[name] = item
        name = item.get("inherits")
    result = {}
    for item in reversed(chain.values()):
        result.update(item)
    if kind != "machine_model" and result["instantiation"] != "true":
        raise ValueError("not a leaf")
    return result


def profiles(root, target, pins):
    index = "profiles/Elegoo.json"
    raw = (root / index).read_bytes()
    pins[index] = digest(raw)
    catalog = json.loads(raw)
    model = MODELS[target]
    resolve(root, catalog, "machine_model", model, pins)
    machine = resolve(root, catalog, "machine", model + " 0.4 nozzle", pins)
    process = resolve(root, catalog, "process", machine["default_print_profile"], pins)
    (pla,) = machine["default_filament_profile"]
    filament = resolve(root, catalog, "filament", pla, pins)
    if machine["printer_model"] != model or machine["nozzle_diameter"] != ["0.4"]:
        raise ValueError("machine mismatch")
    for profile in (process, filament):
        if machine["name"] not in profile["compatible_printers"]:
            raise ValueError("incompatible profile")
    return {"machine": machine, "process": process, "filament": filament}


def prepare(root, out):
    pins = {}
    for path in [
        root / "profiles/BBL/cli_config.json",
        root / "profiles/Elegoo/flush/flush_volumes.json",
        *root.glob("flush/*.txt"),
        *root.glob("info/*.json"),
    ]:
        pins[str(path.relative_to(root))] = digest(path.read_bytes())
    for target in MODELS:
        dest = out / target
        dest.mkdir()
        for kind, preset in profiles(root, target, pins).items():
            (dest / f"{kind}.json").write_text(json.dumps(preset, sort_keys=True))
        (dest / "black.stl").write_bytes(box(116 if target == "ECC2" else 124))
        (out / f"{target}.stl").write_bytes(rib(target))
        if target == "ECC2":
            (dest / "white.stl").write_bytes(box(132))
    return pins


if __name__ == "__main__":
    resources, fixtures = map(Path, sys.argv[1:])
    paths = prepare(resources, fixtures)
    for path, pin in sorted(paths.items()):
        print(f"{pin}  {path}")
