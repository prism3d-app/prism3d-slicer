"""Reverse the ARM64 experiment in a disposable AMD64 build, without slicing."""

import json
import re
import shutil
import subprocess
from pathlib import Path

if __package__:
    from . import contraction
else:
    import contraction  # Standalone in the build stage.

SOURCE = Path("orca/src/libslic3r")
# VariableWidth already includes the native #71 observation patch.
PINS = {
    "VariableWidth.cpp": "c1cfd1f9058dbe59a3fee8e2ae029f05f31e9001561fefb9e283487b00ac076a",
    "Flow.cpp": "d8c6226c700f01ccb56895f52bc55171e038abaebce3434b5c260c765e260e8b",
}
FUNCTIONS = {
    "VariableWidth.cpp": (
        "ExtrusionMultiPath thick_polyline_to_multi_path(",
        "static ExtrusionPaths thick_polyline_to_extrusion_paths_2(",
    ),
    "Flow.cpp": ("float Flow::rounded_rectangle_extrusion_spacing(",),
}
# Control for AVX code generation and changed inlining independent of FMA.
MODES = {
    "base": ("base", "base"), "width": ("fma", "base"), "both": ("fma", "fma"),
    "flow": ("base", "fma"), "avx": ("avx", "avx"),
}


def specialize(original, unit, target):
    if target not in ("avx", "fma"):
        raise ValueError("unexpected target")
    for name in FUNCTIONS[unit]:
        if original.count("\n" + name) != 1:
            raise ValueError(f"unexpected definition in {unit}")
        original = original.replace("\n" + name, f'\n__attribute__((target("{target}"))) ' + name)
    return original


def scalar_count(assembly):
    return len(re.findall(r"^\s*[0-9a-f]+:\s+vfn?m(?:add|sub)(?:132|213|231)ss\s", assembly, re.M))


def check_objects(rows):
    for column, unit in enumerate(FUNCTIONS):
        seen = {}
        for mode, targets in MODES.items():
            target = targets[column]
            record = rows[mode][unit]
            if (record[1] > 0) != (target == "fma"):
                raise ValueError(f"unexpected scalar FMA count for {mode}/{unit}")
            if seen.setdefault(target, record) != record:
                raise ValueError(f"unexpected object drift for {mode}/{unit}")
        if len({record[0] for record in seen.values()}) != 3:
            raise ValueError(f"non-distinct object variants for {unit}")


def sources():
    for unit, pin in PINS.items():
        if contraction.digest(SOURCE / unit) != pin:
            raise ValueError(f"changed source: {unit}")
    return {unit: (SOURCE / unit).read_text() for unit in FUNCTIONS}


def relink(original, targets):
    for (unit, text), target in zip(original.items(), targets, strict=True):
        path = SOURCE / unit
        updated = text if target == "base" else specialize(text, unit, target)
        if path.read_text() != updated:
            path.write_text(updated)
    subprocess.run(["cmake", "--build", contraction.BUILD, "--target", "reference", "-j1"], check=True)


def inspect(path):
    text = subprocess.check_output(["objdump", "-d", "--no-show-raw-insn", path], text=True)
    return contraction.digest(path), scalar_count(text)


def build():
    original = sources()
    objects = contraction.locate_objects()
    output = Path("fma")
    output.mkdir()
    rows, pins = {}, {}
    for mode, targets in MODES.items():
        if mode != "base":
            relink(original, targets)
        rows[mode] = {unit: inspect(objects[unit]) for unit in FUNCTIONS}
        driver = output / mode
        shutil.copy2(contraction.DRIVER, driver)
        pins[driver] = contraction.digest(driver)
    check_objects(rows)
    if len(set(pins.values())) != len(MODES):
        raise ValueError("non-distinct AMD64 drivers")
    Path("fma.sha256").write_text("".join(f"{pin}  {path}\n" for path, pin in pins.items()))
    Path("fma.json").write_text(json.dumps(rows, sort_keys=True) + "\n")


if __name__ == "__main__":
    build()
