"""Report the existing CMake link inputs. No object reuse or trusted raw pins."""

import hashlib
import json
import shlex
import subprocess
from pathlib import Path

BUILD = Path("/tmp/build")
PREFIX = 48
ADDITIONS = 8


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def encode(row):
    return json.dumps(row, separators=(",", ":"))


def digest(rows):
    # Preserve linker order, including the two distinct Circle.cpp objects.
    text = "".join(encode(row) + "\n" for row in rows)
    return hashlib.sha256(text.encode()).hexdigest()


def link_inputs(command, target):
    args = shlex.split(command)
    expected = (
        f"cd {BUILD} && /usr/bin/ld -r --gc-sections -u main -o {target}.o".split()
    )
    if args[: len(expected)] != expected:
        raise ValueError(f"review {target} link command")
    return [str(Path(arg).relative_to(BUILD)) for arg in args[len(expected) :]]


def ordered_compiles(entries):
    # Ninja's compilation database also exposes the expanded custom link commands.
    rules = {entry["output"]: entry for entry in entries}
    if len(rules) != len(entries):
        raise ValueError("duplicate Ninja output")
    geometry = link_inputs(rules["CMakeFiles/geometry"]["command"], "geometry")
    extrusion = link_inputs(rules["CMakeFiles/extrusion"]["command"], "extrusion")
    if len(geometry) != PREFIX or extrusion[:PREFIX] != geometry:
        raise ValueError("changed geometry prefix")
    objects = {name for name in rules if name.endswith(".o")}
    if (
        len(extrusion) != PREFIX + ADDITIONS
        or len(objects) != len(extrusion)
        or set(extrusion) != objects
    ):
        raise ValueError("expected 48 + 8 distinct raw objects")
    return [rules[name] for name in extrusion]


def object_row(entry):
    path = BUILD / entry["output"]
    source = Path(entry["file"])
    return [
        entry["output"],
        path.stat().st_size,
        sha256(path),
        str(source),
        sha256(source),
        hashlib.sha256(entry["command"].encode()).hexdigest(),
    ]


def build_inputs():
    frontend = subprocess.check_output(
        ["c++", "-print-prog-name=cc1plus"], text=True
    ).strip()
    paths = [
        Path("/packages"),
        Path("/catalog"),
        Path(frontend),
        *(Path("/usr/bin") / tool for tool in ("cmake", "ninja", "c++", "as", "ld")),
        Path("/print/CMakeLists.txt"),
        Path("/print/refuse.hpp"),
        Path("black.stl"),
        BUILD / "backup.inc",
        BUILD / "libslic3r/libslic3r_version.h",
        BUILD / "libslic3r/Model.hpp",
        BUILD / "libslic3r/Model.cpp",
    ]
    archive = Path("/source.sha256").read_text().split()[0]
    return [["source.tar.gz", archive]] + [[str(path), sha256(path)] for path in paths]


def report():
    entries = json.loads(
        subprocess.check_output(["ninja", "-C", BUILD, "-t", "compdb"])
    )
    rows = [object_row(entry) for entry in ordered_compiles(entries)]
    inputs = build_inputs()
    print("Proposed raw SHA-256 (measurement only, not reviewed):")
    for item in inputs:
        print("Input:", encode(item))
    print(f"Build inputs SHA-256: {digest(inputs)}")
    for index, row in enumerate(rows, 1):
        print(f"Raw {index:02d}: {encode(row)}")
    for name, group in (
        ("geometry", rows[:PREFIX]),
        ("entities", rows[PREFIX:]),
        ("extrusion", rows),
    ):
        size = sum(row[1] for row in group)
        print(
            f"Raw {name}: {len(group)} objects, {size} bytes, SHA-256: {digest(group)}"
        )
