"""Isolated H3C counterfactuals. No archive or settings handoff."""

import hashlib
import json
import math
import os
import re
import struct
from pathlib import Path
from zipfile import ZipFile

import evidence
import verify
from compare import check_source_project, compare_walls
from evidence import require

# Observations, not alternative command pins. The writer must still pass
# check_plate with SOURCE_PAIR before either changed input is tried.
REJECTED = "3934eed17d24b4f1174a5cc833b0211f3f90615a8db0e902acefb3b905d1cafa"
WRITER_MEMBERS = "a2f59cb866a11a94ee3e9e4aabec3188bb29ae19e34cc3019826609b536bb49b"
OBSERVER = Path("build/observer")
LOCK = Path(__file__).with_name("observer.sha256")


def check_lock():
    with OBSERVER.open("rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    require(LOCK.read_text().splitlines() == [f"{digest}  {OBSERVER}"], "Observer drift")
    print("Verified Bambu source observer", digest, flush=True)


def check_positions(lines, mode):
    require(len(lines) == 5, "Missing planner positions")
    for change, line in enumerate(lines, 2):
        match = re.fullmatch(
            rf"H3C position Q{change} writerX=(\S+) seedX=(\S+) parsed=(\S+),(\S+)",
            line,
        )
        require(match, "Unexpected position record")
        writer, seed, x, y = map(float, match.groups())
        center = 128 if change % 2 == 0 else 146
        expected = {"writer": writer, "centers": center, "zero": 0}[mode]
        require(0 <= writer <= 320 and seed == expected == x and y == 265, "Seed drift")


def f32(value):
    # observer.hpp emits nine significant digits, enough to recover a float.
    return struct.unpack("f", struct.pack("f", float(value)))[0]


def check_cooling(line):
    fields = dict(item.split("=") for item in line.split()[2:])
    lower = f32(fields["lower"].split(",")[1])
    selected = f32(fields["selected"].split(",")[1])
    duration = f32(selected - lower)
    require(duration >= 0 and duration == f32(fields["duration"]), "Move time drift")
    drop = int(f32(duration * f32(fields["rate"])))
    target = max(int(f32(fields["floor"])), int(f32(fields["current"])) - drop)
    require(target == int(fields["cool"]), "Injected cooling drift")
    return fields


def check_heaters(lines, events):
    # The injector visits each filament's idle windows together. Sort by
    # pre-insertion IDs, not by observer print order or final line number.
    require(len(lines) == 4, "Missing timed cooling records")
    rows = [check_cooling(line) for line in lines]
    for phase, key, filament, target in (
        ("C", "coolId", "last", "cool"),
        ("W", "heatId", "next", "target"),
    ):
        ordered = sorted(rows, key=lambda row: int(row[key]))
        expected = [(int(row[filament]), int(row[target])) for row in ordered]
        actual = [(e["filament"], e["target"]) for e in events if e["phase"] == phase]
        # Initial heat and final shutdown do not take the timed branch.
        require(len(actual) == 5, "Unexpected heater event count")
        timed = actual[:-1] if phase == "C" else actual[1:]
        require(timed == expected, "Heater events disagree with source timing")


def split_log(log, mode):
    hooks = {"position": [], "route": [], "cooling": []}
    diagnostics = []
    for line in log.decode().splitlines(keepends=True):
        marker = re.match(r"H3C (position|route|cooling) ", line)
        if not marker:
            diagnostics.append(line)
        else:
            hooks[marker[1]].append(line.rstrip())
    expected = Path("expected").read_text()
    actual = "".join(diagnostics)
    if mode != "writer":
        # The pair processor sees a different number of travel moves.
        moves = re.search(r"(?m)^pair moves: ([0-9]+) warnings: \[\]$", actual)
        require(moves and 0 < int(moves[1]) <= 4096, "Missing pair move count")
        expected = expected.replace("pair moves: 1676", f"pair moves: {moves[1]}")
    require(actual == expected, "Observer diagnostic drift")
    return hooks


def printed(grid, origin):
    # GCode::point_to_gcode and GCodeWriter's std::round for positive
    # H3C coordinates with zero extruder offset. Not a command tolerance.
    mm = grid * 0.00001 + origin
    require(0 <= mm <= 320, "Unexpected tower position")
    return math.floor(mm * 1000 + 0.5) / 1000


def check_routes(rows, routes):
    require(len(rows) == 5, "Missing planner paths")
    for route, row in zip(routes, rows, strict=True):
        prefix = f"H3C route Q{route['change']} origin="
        require(row.startswith(prefix), "Wrong planner change")
        origin, *points = row[len(prefix) :].split()
        dx, dy = map(float, origin.split(","))
        for point, fields in zip(points, route["approachXY"], strict=True):
            x, y = map(int, point.split(","))
            position = [printed(x, dx), printed(y, dy)]
            require([f[0] for f in fields] == ["X", "Y"], "Missing printed XY")
            require(position == [float(f[1:]) for f in fields], "Planner XY drift")


def compare_stream(commands, mode):
    digest = verify.sha(commands)
    trace = evidence.rejected_pair(commands, digest, evidence.SOURCE_PAIR)
    trace.update(
        mode=mode,
        matchesSource=digest == evidence.SOURCE_PAIR,
        matchesReviewedRelease=digest == evidence.COMMANDS["pair"],
        matchesRejectedRelease=digest == REJECTED,
    )
    print("Blocked H3C source observer", json.dumps(trace), flush=True)
    require("tower" in trace, "Cannot align observer to the pinned XY extrusions")
    require(not any(r["macroXMoves"] for r in trace["tower"]), "Macro changed X")
    return trace


def pair_trace(factory, mode):
    # Only the writer control goes through normal source admission. For
    # changed seeds inspect the local output and compare, never accept it.
    path = Path("pair.3mf")
    require(0 < path.stat().st_size <= 512 * 1024, "Observer archive size")
    require(not Path("pair.work").exists(), "Model scratch not removed")
    native = factory["pair"]
    gcode = Path("pair.gcode").read_bytes()
    with ZipFile(path) as archive:
        evidence.check_metadata(archive, "pair", "N10", native)
        check_source_project(
            native, json.loads(archive.read("Metadata/project_settings.config"))
        )
        commands = evidence.read_commands(archive, gcode)
    trace = compare_stream(commands, mode)
    compare_walls(factory["pair_walls"], gcode.decode(), native["extruder_offset"])
    return trace


def launch(mode):
    check_lock()
    print("H3C source control", mode, flush=True)
    return verify.capture(str(OBSERVER), env={**os.environ, "BAMBU_ROUTE_CONTROL": mode})


def observe(mode):
    log = launch(mode)
    factory, _ = verify.read_settings()
    for name, case, model in verify.CASES:
        if case != "pair":
            verify.inspect_source(factory, name, case, model)
    if mode == "writer":
        members = verify.inspect_source(factory, "pair", "pair", "N10")
        pin = verify.sha(json.dumps(members, sort_keys=True).encode())
        require(pin == WRITER_MEMBERS, "Writer observer changed source members")
    trace = pair_trace(factory, mode)
    hooks = split_log(log, mode)
    check_positions(hooks["position"], mode)
    check_routes(hooks["route"], trace["tower"])
    check_heaters(hooks["cooling"], trace["temperatures"])
    verify.clear_outputs(factory)


def run():
    for control in ("writer", "zero", "centers"):
        observe(control)


if __name__ == "__main__":
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    run()
