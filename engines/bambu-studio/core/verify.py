"""Inspect only the source probe's three synthetic outputs, inside /tmp."""

import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import date
from pathlib import Path
from zipfile import ZipFile

from compare import check_source_project, compare_walls
from evidence import COMMANDS, GCODE, check_plate, require

SETTINGS = "9a8fc25c8a37c02519ef50e742b2619f43cda20ad6a6da96f2f2b727cdee8003"
CASES = (("P1S", "source", "C12"), ("H3C", "single", "N10"), ("pair", "pair", "N10"))
PART = re.compile(
    rb'(<part id="[0-9]+" subtype="normal_part" uuid=")'
    rb'([0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12})(">)'
)
DATE = re.compile(
    rb'(<metadata name="(CreationDate|ModificationDate)">)'
    rb"([0-9]{4}-[0-9]{2}-[0-9]{2})(</metadata>)"
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def member_hashes(archive, count):
    """Compare every unpacked byte except the writer's random IDs and dates."""
    hashes = {}
    for name in sorted(archive.namelist()):
        data = archive.read(name)
        if name == "Metadata/model_settings.config":
            ids = [m[2] for m in PART.finditer(data)]
            require(len(ids) == len(set(ids)) == count, "Unexpected part UUIDs")
            data = PART.sub(rb"\1<uuid>\3", data)
        if name == "3D/3dmodel.model":
            fields = [
                (m[2], date.fromisoformat(m[3].decode())) for m in DATE.finditer(data)
            ]
            require(
                [key for key, _ in fields] == [b"CreationDate", b"ModificationDate"]
                and fields[0][1] == fields[1][1],
                "Unexpected model dates",
            )
            data = DATE.sub(rb"\1<date>\4", data)
        hashes[name] = sha(data)
    return hashes


def inspect_source(factory, name, mode, model):
    path = Path(name + ".3mf")
    require(0 < path.stat().st_size <= 512 * 1024, "Source archive size")
    require(not Path(name + ".work").exists(), "Model scratch not removed")
    native = factory[name]
    gcode = Path(name + ".gcode").read_bytes()
    with ZipFile(path) as archive:
        report = check_plate(archive, mode, model, native, gcode, from_core=True)
        check_source_project(
            native, json.loads(archive.read("Metadata/project_settings.config"))
        )
        members = member_hashes(archive, len(native["filament_ids"]))
    report["matchedWallBounds"] = compare_walls(
        factory[name + "_walls"], gcode.decode(), native["extruder_offset"]
    )
    report["matchesReleaseCommands"] = report["commands"] == COMMANDS[mode]
    report.update(
        archiveSha256=sha(path.read_bytes()),
        gcodeSha256=members[GCODE],
        projectSha256=members["Metadata/project_settings.config"],
        membersSha256=sha(json.dumps(members, sort_keys=True).encode()),
    )
    print(name, "blocked", json.dumps(report, sort_keys=True), file=sys.stderr)
    return members


def capture(executable, *, env=None):
    with Path("log").open("wb") as log:
        result = subprocess.run(
            ["timeout", "-k", "2", "45", executable],
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            env=env,
        )
    actual = re.sub(
        rb"(?m)^\[[0-9:. -]+\] \[0x[0-9a-f]+\] ", b"", Path("log").read_bytes()
    )
    sys.stderr.buffer.write(actual)
    result.check_returncode()
    return actual


def launch():
    actual = capture("build/factory")
    require(actual == Path("expected").read_bytes(), "Source diagnostic drift")


def read_settings():
    factory = {f.stem: json.loads(f.read_bytes()) for f in Path.cwd().glob("*.json")}
    settings = (json.dumps(factory, sort_keys=True) + "\n").encode()
    pin = sha(settings)
    print("Source settings SHA-256", pin, file=sys.stderr)
    require(pin == SETTINGS, "Source settings drift")
    return factory, settings


def clear_outputs(factory):
    # The pinned ELF writes fixed paths in /tmp. Remove only the outputs
    # just verified, so no later launch can pass by reusing a stale file.
    for name in factory:
        Path(name + ".json").unlink()
    for name, _, _ in CASES:
        Path(name + ".gcode").unlink()
        Path(name + ".3mf").unlink()


def sample(number):
    print("Bambu source launch", number, file=sys.stderr)
    launch()
    factory, settings = read_settings()
    members = {
        name: inspect_source(factory, name, mode, model) for name, mode, model in CASES
    }
    clear_outputs(factory)
    return settings, members


def series():
    settings, first = sample(1)
    for number in (2, 3):
        _, current = sample(number)
        for name in first:
            changed = sorted(
                key
                for key in first[name].keys() | current[name].keys()
                if current[name].get(key) != first[name].get(key)
            )
            require(not changed, f"Source launch {number} {name} member drift: {changed}")
    print("Bambu source: 3 launches agreed; qualification blocked", file=sys.stderr)
    return settings


if __name__ == "__main__":
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    sys.stdout.buffer.write(series())
