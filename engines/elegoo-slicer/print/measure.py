"""Verify the run-local ARM64 geometry inputs before the extrusion partial link."""

import hashlib
import json
import shlex
import subprocess
from pathlib import Path

BUILD = Path("/tmp/build")
PREFIX = 48
ADDITIONS = 8
# #167: historical ARM64 measurements at 3f4c6c59, runs 52835587950 and 52835604974.
INPUTS = "8935e34e2e2cae0210283b3b0b1ad05ddbc031b6571d96ee6b836127af696778"
GEOMETRY = "26ca959726fed6a93c174cdb565b295bcbdee1f035671cdf2b2941d8966b991b"
ENTITIES = "2ea548cb196f1d8c8665de93a9322a15e9fa8bc85e514f052f05d6f408653c65"
EXTRUSION = "3a08d27fc05c93560bc2de9a3e82cb952c46b43ef1ff570a0f5aa32c86403cbf"


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def encode(row):
    return json.dumps(row, separators=(",", ":"))


def digest(rows):
    # Preserve linker order, including the two distinct Circle.cpp objects.
    text = "".join(encode(row) + "\n" for row in rows)
    return hashlib.sha256(text.encode()).hexdigest()


def linker(target):
    return ["/usr/bin/ld", "-r", "--gc-sections", "-u", "main", "-o", f"{target}.o"]


def link_inputs(command, target):
    args = shlex.split(command)
    expected = ["cd", str(BUILD), "&&", *linker(target)]
    if args[: len(expected)] != expected:
        raise ValueError(f"review {target} link command")
    paths = [Path(arg).relative_to(BUILD) for arg in args[len(expected) :]]
    if any(".." in path.parts for path in paths):
        raise ValueError("raw object outside build directory")
    return list(map(str, paths))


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
    if not path.is_file() or path.resolve() != path:
        raise ValueError(f"expected a regular raw object: {path}")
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
        BUILD / "libslic3r_version.h",
        BUILD / "libslic3r/Model.hpp",
        BUILD / "libslic3r/Model.cpp",
    ]
    archive = Path("/source.sha256").read_text().split()[0]
    return [["source.tar.gz", archive]] + [[str(path), sha256(path)] for path in paths]


def verified_prefix():
    inputs = build_inputs()
    if digest(inputs) != INPUTS:
        raise ValueError("unreviewed ARM64 build inputs")
    entries = json.loads(
        subprocess.check_output(["ninja", "-C", BUILD, "-t", "compdb"])
    )
    compiles = ordered_compiles(entries)
    prefix = [object_row(entry) for entry in compiles[:PREFIX]]
    if digest(prefix) != GEOMETRY:
        raise ValueError("unreviewed raw geometry inputs")
    return inputs, prefix, compiles[PREFIX:]


def verified_inputs():
    inputs, prefix, additions = verified_prefix()
    entities = [object_row(entry) for entry in additions]
    if digest(entities) != ENTITIES:
        raise ValueError("unreviewed raw entity inputs")
    rows = prefix + entities
    if digest(rows) != EXTRUSION:
        raise ValueError("unreviewed raw extrusion inputs")
    return inputs, rows


def handoff():
    # The producer's tmpfs is the handoff, not a manifest or a GC-linked object.
    verified_prefix()
    print("Verified ARM64 geometry handoff before building entities", flush=True)
    subprocess.run(
        ["cmake", "--build", BUILD, "-j1", "--target", "entities"], check=True
    )
    # Re-read after compilation. Don't give Ninja another chance to rebuild inputs.
    _, rows = verified_inputs()
    command = [*linker("extrusion"), *(str(BUILD / row[0]) for row in rows)]
    print(f"Verified ARM64 raw inputs; cd {BUILD} && {shlex.join(command)}", flush=True)
    subprocess.run(command, cwd=BUILD, check=True)


def report():
    inputs, rows = verified_inputs()
    print("Verified ARM64 raw SHA-256 (partial link only):")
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


if __name__ == "__main__":
    raise SystemExit("ELEGOO partial link retired; offline analysis only")
