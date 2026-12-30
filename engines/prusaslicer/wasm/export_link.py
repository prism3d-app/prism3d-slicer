"""Measure strict, deliberately incomplete links. Never execute a module."""

import hashlib
import re
import subprocess
from pathlib import Path

LLVM = Path("/emsdk/upstream/bin")
PROBE = Path("/probe")
ROOT = "_ZN6Slic3r5Print12export_gcodeE"
GENERATOR = "_ZN6Slic3r14GCodeGenerator9do_exportE"
OUTPUT = "_ZN6Slic3r14prism3d_outputE"
WRITER = re.compile(r"^_ZNK?6Slic3r11GCodeWriter")
READER = re.compile(r"^_ZNK?6Slic3r11GCodeReader")


def export_root(symbols):
    roots = [name for name in re.findall(r"^\S+\s+T\s+(\S+)$", symbols, re.M)
             if name.startswith(ROOT)]
    if len(roots) != 1:
        raise ValueError("expected one upstream Print::export_gcode definition")
    return roots[0]


def missing_symbols(diagnostics):
    # Accept only the linker's undefined references and the driver's
    # corresponding failure trailer. A missing object or a broken compiler
    # must not look like a successful dependency measurement.
    missing = set()
    for line in diagnostics.splitlines():
        match = re.fullmatch(r"wasm-ld: error: .+: undefined symbol: (\S+)", line)
        if match:
            missing.add(match[1])
        elif not re.fullmatch(r"em(?:cc|\+\+): error: '.*wasm-ld .*' failed \(returned 1\)", line):
            raise ValueError(f"unexpected export link diagnostic: {line[:240]}")
    if not missing or len(missing) > 512:
        raise ValueError("empty or oversized export dependency inventory")
    return missing


def probe(root, objects):
    output = PROBE / "unlinked.wasm"
    # Same entry points, system libraries, resource flags and offline
    # wrappers as the reviewed planner. Root one additional definition.
    command = ["sh", "link-plan.sh", str(output), *objects, f"-Wl,--no-demangle,--export={root}"]
    result = subprocess.run(command, capture_output=True, text=True, timeout=120)
    if result.returncode != 1 or output.exists() or result.stdout:
        raise ValueError("expected a strict unresolved link with no module")
    return missing_symbols(result.stderr)


def check_stages(planner, generator, with_io):
    if not any(name.startswith(GENERATOR) for name in planner):
        raise ValueError("Print did not require the generator")
    if any(name.startswith(GENERATOR) for name in generator | with_io):
        raise ValueError("generator definition missing")
    if not any(name.startswith(OUTPUT) for name in generator & with_io):
        raise ValueError("expected the unresolved bounded output hook")
    for pattern in (WRITER, READER):
        if not any(map(pattern.match, generator)) or any(map(pattern.match, with_io)):
            raise ValueError("reader/writer dependency did not resolve")


def inventory(label, symbols):
    # Hash full mangled names, not abbreviated human-readable labels.
    raw = "".join(name + "\n" for name in sorted(symbols)).encode()
    print(f"{label}: {len(symbols)} symbols sha256={hashlib.sha256(raw).hexdigest()}")
    if not symbols:
        return
    names = subprocess.check_output([LLVM / "llvm-cxxfilt"], input=raw).decode()
    for name in sorted({line.partition("(")[0] for line in names.splitlines()}):
        print(f"  {name[:160]}")


def report():
    symbols = subprocess.check_output(
        [LLVM / "llvm-nm", "--defined-only", "--extern-only", "print/Print.o"], text=True
    )
    root = export_root(symbols)
    objects = sorted(Path("print").glob("*.o")) + sorted(Path(".").glob("*.o"))
    planner = probe(root, objects)
    objects.append(Path("/tmp/GCode.o"))
    generator = probe(root, objects)
    with_io = probe(root, [*objects, PROBE / "GCodeWriter.o", PROBE / "GCodeReader.o"])
    check_stages(planner, generator, with_io)
    print("Prusa Print::export_gcode: NO-GO; static unresolved symbols only")
    inventory("Planner plus export root", planner)
    inventory("With generator", generator)
    inventory("Resolved by writer and reader", generator - with_io)
    inventory("Introduced by writer and reader", with_io - generator)
    inventory("Remaining with writer and reader", with_io)


if __name__ == "__main__":
    report()
