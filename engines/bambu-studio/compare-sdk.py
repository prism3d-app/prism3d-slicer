"""Diagnose one pinned H3C fixture; never qualify or return printer output."""

import json
import re
import sys
from base64 import b64decode
from collections import Counter
from io import BytesIO
from itertools import zip_longest
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from .evidence import GCODE, executable_lines, metadata, positive_xy_indices, read_commands, require
from .infill_trace import diagnose
from .presets import digest
from .stock.verify_archives import H3C_BOX, H3C_ORIGIN, read_object_mesh, verify_project_model

SETTINGS = "Metadata/project_settings.config"


def gcode_settings(gcode):
    # Stock GCode::append_full_config emits serialized options, not the
    # saved project JSON. Keep vector cardinality and native serialization.
    lines = gcode.decode().splitlines()
    start, end = "; CONFIG_BLOCK_START", "; CONFIG_BLOCK_END"
    require(lines.count(start) == lines.count(end) == 1, "Invalid G-code config block")
    entries = lines[lines.index(start) + 1:lines.index(end)]
    require(entries, "Empty G-code config block")
    result = {}
    for entry in entries:
        match = re.fullmatch(r"; ([A-Za-z][A-Za-z0-9_]*) = (.*)", entry)
        require(match is not None and match[1] not in result, "Malformed or repeated G-code option")
        result[match[1]] = match[2]
    return result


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


def layers(native, browser, trace_infill):
    def blocks(gcode):
        _, *body = gcode.split(b"; CHANGE_LAYER")
        return body
    report = []
    for a, b in zip(blocks(native), blocks(browser), strict=True):
        az, bz = [re.search(rb"(?m)^; Z_HEIGHT: (.+)$", block)[1] for block in (a, b)]
        require(az == bz, "Different layer heights")
        commands = [executable_lines(block) for block in (a, b)]
        row = {
            "z": az.decode(), **compare_commands(*commands),
            "positiveXY": [len(list(positive_xy_indices(lines))) for lines in commands],
        }
        if trace_infill and (trace := diagnose(a, b)) is not None:
            row["infill"] = trace
        report.append(row)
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
        for archive in (a, b):
            verify_project_model(archive, *read_object_mesh(archive), H3C_BOX, H3C_ORIGIN)
        raw_a, raw_b = a.read(GCODE), b64decode(browser["gcode"], validate=True)
        ordered = [read_commands(z, raw) for z, raw in ((a, raw_a), (b, raw_b))]
        config = [json.loads(z.read(SETTINGS)) for z in (a, b)]
        plate = [plate_metadata(z) for z in (a, b)]
    changed = compare_commands(*(data.split(b"\n") for data in ordered))
    settings = differences(*config)
    gcode_config = [gcode_settings(raw) for raw in (raw_a, raw_b)]
    serialized = differences(*gcode_config)
    trace_infill = all(cfg.get("use_relative_e_distances") == "1" for cfg in gcode_config)
    plate_delta = differences(*plate)
    match = not (changed["different"] or any(
        any(delta.values()) for delta in (settings, serialized, plate_delta)
    ))
    return {
        "status": "match" if match else "mismatch", "qualification": "blocked",
        "worldBoundsMm": [H3C_ORIGIN, tuple(map(sum, zip(H3C_ORIGIN, H3C_BOX)))],
        "commands": changed, "layers": layers(raw_a, raw_b, trace_infill),
        "savedSettings": settings, "gcodeSettings": serialized, "plateMetadata": plate_delta,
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
