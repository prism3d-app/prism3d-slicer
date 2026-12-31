"""Measure strict, deliberately incomplete links. Never execute a module."""

import hashlib
import io
import re
import subprocess
import sys
from contextlib import redirect_stdout
from pathlib import Path

LLVM = Path("/emsdk/upstream/bin")
PROBE = Path("/probe")
ROOT = "_ZN6Slic3r5Print12export_gcodeE"
GENERATOR = "_ZN6Slic3r14GCodeGenerator9do_exportE"
OUTPUT = "_ZN6Slic3r14prism3d_outputE"
WRITER = re.compile(r"^_ZNK?6Slic3r11GCodeWriter")
READER = re.compile(r"^_ZNK?6Slic3r11GCodeReader")

# Full 214-line #174 control: four object hashes and five inventories,
# including the raw-name hashes that distinguish overloaded methods.
BASELINE = "dd44978347206b5d89a33f770645fc71a394dc321409422b2ac63402b827272d"
# Both #177 ARM64 jobs reproduced these 298 lines, including #174, the
# motion object hashes and the 15-symbol inventory before seam placement.
MOTION_BASELINE = "df689011cf424b89eebf823c5c616b40cff1998c97a84165baf1241620b028a3"
# #185: the complete 330-line report, including the 12 remaining symbols.
SEAM_BASELINE = "c127b2599cb9a5c322ebc010d3fc8075b5c9e1463ab683838f5784ecdb3136ec"
GENERATOR_OBJECT = Path("/tmp/GCode.o")
IO_OBJECTS = (PROBE / "GCodeWriter.o", PROBE / "GCodeReader.o")
MOTION = (
    "Geometry/ArcWelder",
    "GCode/SmoothPath",
    "GCode/SeamScarf",
    "GCode/ExtrusionOrder",
    "GCode/PrintExtents",
    "GCode/LabelObjects",
    "JumpPointSearch",
    "GCode/Travels",
    "GCode/AvoidCrossingPerimeters",
    "GCode/RetractWhenCrossingPerimeters",
    "GCode/Wipe",
    "GCode/WipeTowerIntegration",
    "GCode/SpiralVase",
    "GCode/CoolingBuffer",
    "GCode/PressureEqualizer",
)
# SeamScarf is already in MOTION. Visibility samples a decimated mesh;
# keep the actual sampling, edge collapse and normal generation definitions.
SEAMS = (
    "GCode/SeamPlacer",
    "GCode/SeamChoice",
    "GCode/SeamPerimeters",
    "GCode/SeamShells",
    "GCode/SeamGeometry",
    "GCode/SeamAligned",
    "GCode/SeamRear",
    "GCode/SeamRandom",
    "GCode/SeamPainting",
    "GCode/ModelVisibility",
    "TriangleSetSampling",
    "ShortEdgeCollapse",
    "NormalUtils",
)
PLACER_METHODS = (
    "_ZN6Slic3r5Seams6Placer10get_paramsE",
    "_ZN6Slic3r5Seams6Placer4initE",
    "_ZNK6Slic3r5Seams6Placer10place_seamE",
)
FIND_REPLACE = ("GCode/FindReplace",)
FIND_REPLACE_METHODS = (
    # The delegating constructor may reference either ABI entry point.
    # The locked inventory must contain exactly one, not both.
    ("_ZN6Slic3r16GCodeFindReplaceC1E", "_ZN6Slic3r16GCodeFindReplaceC2E"),
    "_ZN6Slic3r16GCodeFindReplace13process_layerE",
)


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


def object_hash(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    print(f"{digest.hexdigest()}  {path}")


def baseline():
    symbols = subprocess.check_output(
        [LLVM / "llvm-nm", "--defined-only", "--extern-only", "print/Print.o"], text=True
    )
    root = export_root(symbols)
    objects = sorted(Path("print").glob("*.o")) + sorted(Path(".").glob("*.o"))
    planner = probe(root, objects)
    objects.append(GENERATOR_OBJECT)
    generator = probe(root, objects)
    objects.extend(IO_OBJECTS)
    with_io = probe(root, objects)
    check_stages(planner, generator, with_io)
    for path in (Path("print/Print.o"), GENERATOR_OBJECT, *IO_OBJECTS):
        object_hash(path)
    print("Prusa Print::export_gcode: NO-GO; static unresolved symbols only")
    inventory("Planner plus export root", planner)
    inventory("With generator", generator)
    inventory("Resolved by writer and reader", generator - with_io)
    inventory("Introduced by writer and reader", with_io - generator)
    inventory("Remaining with writer and reader", with_io)
    return root, objects, with_io


def compile_units(units):
    # Keep these outside both planner globs until their explicit link step.
    objects = []
    for unit in units:
        source = Path("src/libslic3r") / f"{unit}.cpp"
        obj = PROBE / source.with_suffix(".o").name
        if obj.exists():
            raise ValueError(f"duplicate export object: {obj.name}")
        subprocess.run(
            ["em++", "@flags", "-c", source, "-o", obj], check=True,
            stdout=sys.stderr, timeout=120,
        )
        object_hash(obj)
        objects.append(obj)
    return objects


def check_motion(before, after, definitions):
    # Compare exact names, not the shortened inventory labels. Do not
    # credit discarded references or silently count new dependencies as
    # progress. The separate output policy boundary must stay unresolved.
    resolved = before - after
    if resolved != (before & definitions):
        raise ValueError("motion resolution does not match upstream definitions")
    # These units cover 50 distinct method labels in #174, before overloads.
    if len(resolved) < 50 or len(after) >= len(before):
        raise ValueError("insufficient export motion dependency reduction")
    if not any(name.startswith(OUTPUT) for name in before & after):
        raise ValueError("changed bounded output boundary")


def check_exact(before, after, definitions, methods, label):
    # Prefixes identify the required methods in a verified baseline. Match
    # their full mangled signatures against both definitions and link deltas.
    expected = set()
    for prefix in methods:
        matches = {name for name in before if name.startswith(prefix)}
        if len(matches) != 1:
            raise ValueError(f"expected one signature per {label} method")
        expected.update(matches)
    if (before & definitions) != expected:
        raise ValueError(f"{label} resolution does not match upstream definitions")
    remaining = before - expected
    if after != remaining:
        # Failed probes do not export the report. Retain the unexpected
        # dependencies in the build log without exposing any profile values.
        with redirect_stdout(sys.stderr):
            inventory(f"Unexpected after {label}", after - remaining)
            inventory(f"Unexpectedly removed by {label}", remaining - after)
        raise ValueError(f"expected only {label} to resolve and no new dependencies")


def check_seams(before, after, definitions):
    check_exact(before, after, definitions, PLACER_METHODS, "seams")


def check_find_replace(before, after, definitions):
    check_exact(before, after, definitions, FIND_REPLACE_METHODS, "find/replace")


def extend(root, objects, before, label, units, check):
    added = compile_units(units)
    combined = [*objects, *added]
    after = probe(root, combined)
    definitions = subprocess.check_output(
        [LLVM / "llvm-nm", "--defined-only", "--extern-only", "-j", *added], text=True
    ).splitlines()
    check(before, after, set(definitions))
    inventory(f"Resolved by {label}", before - after)
    inventory(f"Introduced by {label}", after - before)
    inventory(f"Remaining with {label}", after)
    return combined, after


def verify_report(control, number, expected):
    if hashlib.sha256(control.getvalue().encode()).hexdigest() != expected:
        raise ValueError(f"review changed #{number} export link baseline")
    control.write(f"Verified #{number} baseline sha256={expected}\n")


def report():
    control = io.StringIO()
    with redirect_stdout(control):
        root, objects, before = baseline()
        verify_report(control, 174, BASELINE)
        objects, before = extend(root, objects, before, "motion", MOTION, check_motion)
        verify_report(control, 177, MOTION_BASELINE)
        objects, before = extend(root, objects, before, "seams", SEAMS, check_seams)
    verify_report(control, 185, SEAM_BASELINE)
    print(control.getvalue(), end="")
    extend(root, objects, before, "find/replace", FIND_REPLACE, check_find_replace)


if __name__ == "__main__":
    sys.exit("Modified planner link probe retired; see the PrusaSlicer history at 7e49db8.")
