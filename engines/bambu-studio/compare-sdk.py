"""Diagnose one pinned H3C fixture; never qualify or return printer output."""

import json
import re
import sys
from base64 import b64decode
from collections import Counter
from decimal import Decimal
from io import BytesIO
from itertools import zip_longest
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from .evidence import GCODE, executable_lines, metadata, positive_xy_indices, read_commands, require
from .presets import digest

SETTINGS = "Metadata/project_settings.config"
MODEL = "3D/3dmodel.model"
IDENTITY = ["1", "0", "0", "0", "1", "0", "0", "0", "1"]
BOUNDS = [[128, 132, 0], [136, 140, 1]]


def translation(node):
    matrix = node.attrib["transform"].split()
    require(len(matrix) == 12 and matrix[:9] == IDENTITY, "Expected translation only")
    return list(map(Decimal, matrix[9:]))


def verify_bounds(archive):
    model = ET.fromstring(archive.read(MODEL))
    (item,) = model.findall("{*}build/{*}item")
    (resource,) = model.findall("{*}resources/{*}object")
    require(resource.get("id") == item.get("objectid"), "Wrong build object")
    (component,) = resource.findall("{*}components/{*}component")
    (path,) = [v for k, v in component.attrib.items() if k.endswith("}path")]
    mesh = ET.fromstring(archive.read(path.removeprefix("/")))
    (mesh_object,) = mesh.findall("{*}resources/{*}object")
    require(mesh_object.get("id") == component.get("objectid"), "Wrong mesh object")
    offsets = [sum(axis) for axis in zip(translation(item), translation(component))]
    vertices = [
        [Decimal(vertex.attrib[axis]) + offset for axis, offset in zip("xyz", offsets)]
        for vertex in mesh_object.findall("{*}mesh/{*}vertices/{*}vertex")
    ]
    axes = list(zip(*vertices))
    require([list(map(op, axes)) for op in (min, max)] == BOUNDS, "Different world-space box")


def differences(native, browser):
    return {
        "nativeOnly": sorted(native.keys() - browser.keys()),
        "browserOnly": sorted(browser.keys() - native.keys()),
        "changed": {key: [native[key], browser[key]]
                    for key in sorted(native.keys() & browser.keys()) if native[key] != browser[key]},
    }


def compare_commands(native, browser):
    # Same normalization as the release control: no comments or surrounding
    # whitespace, no numeric normalization, and no dropped executable commands.
    changes = [
        (i, a, b)
        for i, (a, b) in enumerate(zip_longest(native, browser), 1) if a != b
    ]
    first = None
    if changes:
        index, a, b = changes[0]
        first = [index, a.decode() if a else None, b.decode() if b else None]
    return {
        "native": len(native), "browser": len(browser), "different": len(changes),
        "first": first,
    }


def layers(native, browser):
    def blocks(gcode):
        _, *body = gcode.split(b"; CHANGE_LAYER")
        return body
    report = []
    for a, b in zip(blocks(native), blocks(browser), strict=True):
        az, bz = [re.search(rb"(?m)^; Z_HEIGHT: (.+)$", block)[1] for block in (a, b)]
        require(az == bz, "Different layer heights")
        commands = [executable_lines(block) for block in (a, b)]
        report.append({
            "z": az.decode(), **compare_commands(*commands),
            "positiveXY": [len(list(positive_xy_indices(lines))) for lines in commands],
        })
    require(len(report) == 5, "Expected five layers")
    return report


def plate_metadata(archive):
    (plate,) = ET.fromstring(archive.read("Metadata/slice_info.config")).findall("plate")
    (filament,) = plate.findall("filament")
    values = metadata(plate)
    return {
        **{key: values[key] for key in ("index", "printer_model_id", "outside",
                                       "filament_maps", "prediction", "weight")},
        "filament": {key: filament.attrib[key] for key in ("id", "tray_info_idx", "type", "color", "used_g")},
        "sequence": json.loads(archive.read("Metadata/filament_sequence.json"))["plate_1"],
    }


def validate_subject(native, browser):
    for key in ("distribution", "profiles", "target", "format"):
        a, b = (capture["recipe"]["selection"][key] for capture in (native, browser))
        require(a == b, f"Different selection: {key}")


def compare(native, browser):
    validate_subject(native, browser)
    with (ZipFile(BytesIO(b64decode(native["archive"], validate=True))) as a,
          ZipFile(BytesIO(b64decode(browser["archive"], validate=True))) as b):
        verify_bounds(a)
        verify_bounds(b)
        raw_a, raw_b = a.read(GCODE), b64decode(browser["gcode"], validate=True)
        ordered = [read_commands(z, raw) for z, raw in ((a, raw_a), (b, raw_b))]
        config = [json.loads(z.read(SETTINGS)) for z in (a, b)]
        plate = [plate_metadata(z) for z in (a, b)]
    changed = compare_commands(*(data.split(b"\n") for data in ordered))
    settings = differences(*config)
    plate_delta = differences(*plate)
    match = not (changed["different"] or any(settings.values()) or any(plate_delta.values()))
    return {
        "status": "match" if match else "mismatch", "qualification": "blocked",
        "worldBoundsMm": BOUNDS, "commands": changed, "layers": layers(raw_a, raw_b),
        "savedSettings": settings, "plateMetadata": plate_delta,
        "tools": [re.findall(r"(?m)^T\d+\b", data.decode()) for data in ordered],
        "native": {
            "artifact": native["recipe"]["selection"]["build"]["artifactSha256"],
            "commandsSha256": digest(ordered[0]), "gcodeSha256": digest(raw_a),
            "diagnostics": native["evidence"]["diagnostics"],
        },
        "browser": {
            "artifact": browser["wasmSha256"], "chromium": browser["chromium"],
            "worker": browser["recipe"]["selection"]["build"]["adapterSha256"],
            "commandsSha256": digest(ordered[1]), "gcodeSha256": digest(raw_b),
            "diagnostics": Counter(warning["code"] for warning in browser["warnings"]),
        },
    }


if __name__ == "__main__":
    (capture,) = sys.argv[1:]
    native_bytes = sys.stdin.buffer.read(1024 * 1024 + 1)
    require(len(native_bytes) <= 1024 * 1024, "Oversized native capture")
    path = Path(capture)
    require(path.stat().st_size <= 6 * 1024 * 1024, "Oversized Chromium capture")
    native = json.loads(native_bytes)
    browser = json.loads(path.read_bytes())
    result = compare(native, browser)
    print(json.dumps(result, sort_keys=True))
    sys.exit(result["status"] != "match")
