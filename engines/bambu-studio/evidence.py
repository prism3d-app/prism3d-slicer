"""Read only the locally generated one-plate archives. Never extract a project."""

import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from bisect import bisect_left
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

COMMANDS = {
    "source": "ac02f3b3f2decbbf7e698ccf0a04c463a9cfb41df2997592aa661690d5365dea",
    "single": "bb54bc2f1d3485ba85ab1f98dfdcc2fedd4e3d6ca66675ce753efaca38f44f61",
    "sdk-single": "06cd632c9109588ed0f0a791601f6d557ebee8dd4923ba0d74b66959fb854677",
    "pair": "d9df19ef00b61e6a90048767f63ec62bb83669a740abbcf6ef308067cd75e0eb",
    "retarget": "682d6ea43459d5f4fa5a4c90c6db75553c8c6e60a79911fe4a945873de9a4819",
}
# The patched ARM64 pair has different travel, heat and progress commands.
# Keep the release pin independent. Both must reproduce the ordered subset.
SOURCE_PAIR = "4da749285607bf836fea9011574d9915352dcb66b6a63fb45869e3e18f51449d"
PAIR_XY_E = "0cd0d3f20fcd6dad8d1038a39acaa3d2b4d23bac1a540e56468d9d9686e6e156"
# Observed in #99: count, one-based command 406 and an injected cooldown.
PAIR_LANDMARKS = {
    SOURCE_PAIR: (2770, b"M73 P74 R2", b"M104 I0 S174 N0 C"),
    COMMANDS["pair"]: (2769, b"G1 X130.6 Y135.548 E-.57", b"M104 I0 S173 N0 C"),
}
# ARM64 job 163007674371, source trace only. Never a command allowlist.
SOURCE_COUNTS = {
    "M73": 37,
    "M400": 80,
    "injectedM104": 10,
    "approachXY": 19,
    "other": 2624,
}
SOURCE_OTHER = "174894ba63bc30fa5aac20c065a53adafe04cb6955eb45989de46c79452be440"
ESTIMATES = {
    "source": ("416", "0.17"),
    "single": ("463", "0.11"),
    "sdk-single": ("463", "0.11"),
    "pair": ("575", "0.60"),
    "retarget": ("463", "0.11"),
}
GCODE = "Metadata/plate_1.gcode"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def check_members(archive, count):
    expected = {
        "[Content_Types].xml",
        "_rels/.rels",
        "3D/3dmodel.model",
        "3D/_rels/3dmodel.model.rels",
        "Metadata/plate_1.json",
        "Metadata/project_settings.config",
        GCODE,
        GCODE + ".md5",
        "Metadata/_rels/model_settings.config.rels",
        "Metadata/model_settings.config",
        "Metadata/cut_information.xml",
        "Metadata/slice_info.config",
        "Metadata/filament_sequence.json",
        *(f"3D/Objects/object_{i + 1}.model" for i in range(count)),
    }
    require(sorted(archive.namelist()) == sorted(expected), "Unexpected 3MF inventory")
    require(sum(m.file_size for m in archive.infolist()) <= 2**20, "Oversized members")
    require(archive.testzip() is None, "Damaged member")


def metadata(node):
    rows = node.findall("metadata[@key]")
    fields = {r.get("key"): r.get("value") for r in rows}
    require(len(rows) == len(fields), "Duplicate field")
    return fields


def check_identity(archive, model, version, ids, colors):
    root = ET.fromstring(archive.read("3D/3dmodel.model"))
    app = root.findtext("{*}metadata[@name='Application']")
    require(app == "BambuStudio-" + version, "Unexpected producer")
    info = ET.fromstring(archive.read("Metadata/slice_info.config"))
    (plate,) = info.findall("plate")
    data = metadata(plate)
    require(data["index"] == "1" and data["outside"] == "false", "Invalid plate")
    require(data["printer_model_id"] == model, "Wrong model")
    mapping = " ".join(["1"] * len(ids))
    require(data["filament_maps"] == mapping, "Wrong filament map")
    slots = [
        (f.get("id"), f.get("tray_info_idx"), f.get("color"))
        for f in plate.findall("filament")
    ]
    expected = [(str(i + 1), fid, colors[i]) for i, fid in enumerate(ids)]
    require(slots == expected, "Wrong material order")
    settings = ET.fromstring(archive.read("Metadata/model_settings.config"))
    (project_plate,) = settings.findall("plate")
    fields = metadata(project_plate)
    require(
        fields["plater_id"] == "1" and fields["gcode_file"] == GCODE, "Wrong toolpath"
    )
    require(fields["filament_maps"] == mapping, "Wrong project map")
    assignments = [metadata(obj)["extruder"] for obj in settings.findall("object")]
    require(assignments == [s[0] for s in slots], "Wrong part mapping")
    return data


def check_config(archive, expected, exported):
    project = json.loads(archive.read("Metadata/project_settings.config"))
    for key, value in expected.items():
        require(project[key] == exported[key] == value, f"Unexpected {key}")


def check_sequence(sequence, pair):
    expected = {
        "sequence": [1, 2] * 3 if pair else [1],
        "nozzle_sequence": [1, 0] * 3 if pair else [0],
        "optimal_assignment": [0, 0] if pair else [0],
    }
    require(sequence == expected, "Wrong filament or nozzle sequence")


def xy_fields(line):
    return [f.decode() for f in line.split()[1:] if f.startswith((b"X", b"Y"))]


def positive_xy_indices(lines):
    """Indices into the original lines: keep internal whitespace and duplicates."""
    for index, line in enumerate(lines):
        fields = line.split()
        if not fields or fields[0] != b"G1":
            continue
        xy = any(f.startswith((b"X", b"Y")) for f in fields)
        if xy and any(f.startswith(b"E") and float(f[1:]) > 0 for f in fields):
            yield index


def tower_approaches(lines, anchors, motions):
    # The start template also issues G387 and M620 O1. Identify changes
    # by the matching Q/O pair, not by a Y move or T command alone.
    routes = []
    approach = set()
    for start, line in enumerate(lines):
        change = re.fullmatch(rb"M620 Q(\d+)", line)
        if not change:
            continue
        end = lines.index(b"M620 O" + change[1], start + 1)
        anchor = bisect_left(anchors, end)
        require(anchor < len(anchors), "Missing extrusion after toolchange")
        before = bisect_left(motions, start)
        path = motions[
            bisect_left(motions, end) : bisect_left(motions, anchors[anchor])
        ]
        macro = lines[start:end]
        approach.update(path)
        routes.append(
            {
                "change": int(change[1]),
                "nextXYE": anchor + 1,
                "priorXY": xy_fields(lines[motions[before - 1]]) if before else [],
                # The reader can replace X on these moves, not on an M
                # command. Count explicit fields, not inferred positions.
                "macroXMoves": sum(
                    1
                    for s in macro
                    if s.startswith((b"G0 ", b"G1 ", b"G2 ", b"G3 ", b"G387 "))
                    and b" X" in s
                ),
                "G387": [xy_fields(s) for s in macro if s.startswith(b"G387 ")],
                "approachXY": [xy_fields(lines[i]) for i in path],
            }
        )
    return routes, approach


def pair_trace(lines, anchors):
    """Diagnose the pinned mismatch, never an alternative equality test."""
    motions = [
        i
        for i, line in enumerate(lines)
        if line.split()[0] in (b"G0", b"G1", b"G2", b"G3") and xy_fields(line)
    ]
    routes, approach = tower_approaches(lines, anchors, motions)
    counts = Counter()
    temperatures = []
    other = []
    for index, line in enumerate(lines):
        heater = re.fullmatch(rb"M104 I(\d+) S(\d+) N0 ([CW])", line)
        op = line.split()[0]
        if heater:
            # Keep placement relative to the common ordered XY+E sequence,
            # even when progress or an earlier detour shifts line numbers.
            temperatures.append(
                {
                    "command": index + 1,
                    "afterXYE": bisect_left(anchors, index),
                    "filament": int(heater[1]),
                    "target": int(heater[2]),
                    "phase": heater[3].decode(),
                    "wait": index > 0 and lines[index - 1] == b"M400",
                }
            )
            counts["injectedM104"] += 1
        elif index in approach:
            counts["approachXY"] += 1
        elif op in (b"M73", b"M400"):
            counts[op.decode()] += 1
        else:
            other.append(line)
    counts["other"] = len(other)
    return {
        "counts": counts,
        "otherSha256": hashlib.sha256(b"\n".join(other)).hexdigest(),
        "tower": routes,
        "temperatures": temperatures,
    }


def check_landmarks(lines, digest):
    count, first, cooling = PAIR_LANDMARKS[digest]
    require(len(lines) == count and lines[405] == first, "Pair command drift")
    require(cooling in lines, "Pair cooling drift")


def pair_extrusions(lines):
    anchors = list(positive_xy_indices(lines))
    moves = b"\n".join(lines[i] for i in anchors)
    return anchors, hashlib.sha256(moves).hexdigest()


def source_delta(trace):
    return {
        "countDeltaFromSource": {
            key: trace["counts"].get(key, 0) - count
            for key, count in SOURCE_COUNTS.items()
        },
        "sameOtherAsSource": trace["otherSha256"] == SOURCE_OTHER,
    }


def numeric_routes(routes):
    # The only free text in a trace comes from XY fields. Reject the entire
    # detail rather than echoing unverified strings or dropping waypoints.
    return all(
        re.fullmatch(r"[XY]-?[0-9]{1,4}(?:\.[0-9]{1,6})?", field)
        for route in routes
        for point in (route["priorXY"], *route["G387"], *route["approachXY"])
        for field in point
    )


def complete_changes(lines):
    # Ignore the start template's O1, but require every toolchange Q/O in
    # order. Otherwise a missing end could make a route span two macros.
    markers = [
        line
        for line in lines
        if line.startswith((b"M620 Q", b"M620 O")) and line != b"M620 O1"
    ]
    return markers == [
        f"M620 {kind}{change}".encode() for change in range(2, 7) for kind in ("Q", "O")
    ]


def route_detail(report, lines, anchors):
    trace = pair_trace(lines, anchors)
    detail = {**report, **source_delta(trace), **trace}
    if numeric_routes(trace["tower"]) and len(json.dumps(detail)) <= 4000:
        return detail
    return {**report, "detail": "out of bounds"}


def rejected_pair(commands, digest, expected):
    # Diagnostic only. Keep the original refusal even for unparseable streams.
    # Bound work on unknown data and keep the record smaller than the receipt.
    count = commands.count(b"\n") + bool(commands)
    report = {"actual": digest, "expected": expected, "commands": count}
    if count > 4096:
        return report
    lines = commands.splitlines()
    if len(lines) > 405:
        report["command406MatchesRelease"] = (
            lines[405] == PAIR_LANDMARKS[COMMANDS["pair"]][1]
        )
    try:
        anchors, move_hash = pair_extrusions(lines)
        same_moves = len(anchors) == 1230 and move_hash == PAIR_XY_E
        report.update(xyCount=len(anchors), xySha256=move_hash, sameXYE=same_moves)
        # Compare placements only when the shared ordinal axis is intact.
        if not same_moves or not complete_changes(lines):
            return report
        return route_detail(report, lines, anchors)
    except ValueError:
        return {**report, "detail": "unparseable"}


def check_pair(commands, digest):
    lines = commands.splitlines()
    anchors, move_hash = pair_extrusions(lines)
    require(len(anchors) == 1230, "Wrong number of pair XY extrusions")
    require(move_hash == PAIR_XY_E, "Pair XY drift")
    check_landmarks(lines, digest)
    # Keep this separate from the bounded release receipt and factory JSON.
    trace = pair_trace(lines, anchors)
    print("blocked H3C pair", digest, json.dumps(trace), file=sys.stderr)


def executable_lines(gcode):
    lines = (line.partition(b";")[0].strip() for line in gcode.splitlines())
    return [line for line in lines if line]


def read_commands(archive, standalone):
    gcode = archive.read(GCODE)
    require(gcode == standalone, "Changed embedded G-code")
    require(b"; Legal and Compliance Notice" in gcode, "Missing upstream notice")
    # Match the upstream format's sidecar for interoperability only.
    checksum = hashlib.md5(gcode, usedforsecurity=False).hexdigest().upper()
    require(archive.read(GCODE + ".md5").decode() == checksum, "Wrong 3MF checksum")
    return b"\n".join(executable_lines(gcode))


def check_commands(archive, standalone, expected, pair):
    commands = read_commands(archive, standalone)
    digest = hashlib.sha256(commands).hexdigest()
    if pair and expected in PAIR_LANDMARKS and digest != expected:
        report = rejected_pair(commands, digest, expected)
        print("rejected H3C pair", json.dumps(report), file=sys.stderr)
    require(digest == expected, f"Unreviewed commands: {digest}")
    if pair:
        check_pair(commands, digest)
    return commands


def check_metadata(archive, mode, model, expected):
    ids = expected["filament_ids"]
    check_members(archive, len(ids))
    data = check_identity(
        archive, model, expected["version"], ids, expected["filament_colour"]
    )
    require((data["prediction"], data["weight"]) == ESTIMATES[mode], "Estimate drift")
    sequence = json.loads(archive.read("Metadata/filament_sequence.json"))["plate_1"]
    check_sequence(sequence, len(ids) == 2)
    return data, sequence


def check_plate(archive, mode, model, expected, standalone, *, from_core=False):
    ids = expected["filament_ids"]
    digest = SOURCE_PAIR if from_core and mode == "pair" else COMMANDS[mode]
    data, sequence = check_metadata(archive, mode, model, expected)
    commands = check_commands(archive, standalone, digest, len(ids) == 2)
    return {
        "model": model,
        "slots": ids,
        "sequence": sequence,
        "tools": re.findall(r"^T\d+\b", commands.decode(), re.MULTILINE),
        "seconds": int(data["prediction"]),
        "grams": float(data["weight"]),
        "commands": digest,
    }


def inspect(mode, model, expected):
    ids = expected["filament_ids"]
    result = json.loads(Path("result.json").read_bytes())
    (receipt,) = result["sliced_plates"]
    require(result["return_code"] == 0 and receipt["id"] == 1, "Failed slice")
    require(not receipt["warning_message"], "Unexpected plate warning")
    require(receipt["triangle_count"] == 12 * len(ids), "Wrong geometry")
    require([r["filament_id"] for r in receipt["filaments"]] == ids, "Wrong receipt")
    require(0 < Path("plate.3mf").stat().st_size <= 512 * 1024, "Archive size")
    export = json.loads(Path("export.json").read_bytes())
    if mode == "pair":
        # Same canonicalization as core/compare.py. Record the input identity
        # before command rejection can prevent the settings comparison.
        pin = hashlib.sha256(json.dumps(export, sort_keys=True).encode()).hexdigest()
        print("H3C pair release settings SHA-256", pin, file=sys.stderr)
    with ZipFile("plate.3mf") as archive:
        report = check_plate(
            archive, mode, model, expected, Path("plate_1.gcode").read_bytes()
        )
        check_config(archive, expected, export)
    return report
