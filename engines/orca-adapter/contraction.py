"""Offline ARM64 build only. Never run the control or any proposed driver."""

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

# Width, flow, clipping. Each adjacent pair changes exactly one object.
MODES = ("111", "110", "100", "101", "001", "000", "010", "011")
UNITS = ("VariableWidth.cpp", "Flow.cpp", "clipper.engine.cpp")
BUILD = Path("native-build")
DRIVER = BUILD / "reference"


def configure(original, mode):
    lines = original.splitlines(keepends=True)
    for unit, bit in zip(UNITS, mode, strict=True):
        matches = [i for i, line in enumerate(lines) if f"/{unit} " in line and "-ffp-contract=on" in line]
        if len(matches) != 1:
            raise ValueError(f"expected one contraction setting for {unit}")
        if bit == "0":
            index = matches[0]
            lines[index] = lines[index].replace("-ffp-contract=on", "-ffp-contract=off")
    return "".join(lines)


def fused_count(assembly):
    # GNU objdump -d --no-show-raw-insn on AArch64. Only count actual
    # instruction mnemonics, not function names or out-of-line calls.
    return len(re.findall(r"^\s*[0-9a-f]+:\s+(?:fn?m(?:add|sub)|fml[as])\s", assembly, re.M))


def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            value.update(chunk)
    return value.hexdigest()


def inspect_object(path):
    text = subprocess.check_output(["objdump", "-d", "--no-show-raw-insn", path], text=True)
    return digest(path), fused_count(text)


def check_objects(rows):
    for index, unit in enumerate(UNITS):
        separate = rows["000"][unit]
        contracted = rows["111"][unit]
        if separate[0] == contracted[0] or separate[1] >= contracted[1]:
            raise ValueError(f"no distinct contraction evidence for {unit}")
        for mode in MODES:
            expected = contracted if mode[index] == "1" else separate
            if rows[mode][unit] != expected:
                raise ValueError(f"unexpected object drift for {unit} in {mode}")


def locate_objects():
    objects = {}
    for unit in UNITS:
        path, = BUILD.rglob(unit + ".o")
        objects[unit] = path
    return objects


def build():
    cmake = Path("engine/CMakeLists.txt")
    original = cmake.read_text()
    objects = locate_objects()
    output = Path("matrix")
    output.mkdir()
    rows, pins = {}, {}
    for mode in MODES:
        configured = configure(original, mode)
        if mode != "111":
            cmake.write_text(configured)
            subprocess.run(["cmake", "--build", BUILD, "--target", "reference", "-j1"], check=True)
        rows[mode] = {unit: inspect_object(path) for unit, path in objects.items()}
        driver = output / mode
        shutil.copy2(DRIVER, driver)
        pins[driver] = digest(driver)
    check_objects(rows)
    if len(set(pins.values())) != len(MODES):
        raise ValueError("non-distinct contraction drivers")
    Path("matrix.sha256").write_text("".join(f"{pin}  {path}\n" for path, pin in pins.items()))
    Path("objects.json").write_text(json.dumps(rows, sort_keys=True) + "\n")


if __name__ == "__main__":
    build()
