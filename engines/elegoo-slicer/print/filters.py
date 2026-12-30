"""Measure the ABI dependency delta separately from the demangled inventory."""

import re
import subprocess
from collections import Counter

# Require retained vendor implementations, including the two global helpers.
ENTRIES = (
    "Slic3r::GCodeWriter::extrude_to_xy",
    "Slic3r::GCodeWriter::set_bed_temperature",
    "Slic3r::Extruder::retract",
    "Slic3r::GCodeReader::parse_line_internal",
    "Slic3r::CoolingBuffer::process_layer",
    "Slic3r::FanMover::process_gcode",
    "Slic3r::PressureEqualizer::process_layer",
    "Slic3r::SpiralVase::process_layer",
    "Slic3r::AdaptivePAProcessor::process_layer",
    "AdaptivePAInterpolator::parseAndSetData",
    "PchipInterpolatorHelper::interpolate",
)

# Raw spellings distinguish overloads and preserve the reference types.
ADDED = {
    "_ZN6Slic3r10ArcSegment15calc_arc_lengthEN5Eigen6MatrixIfLi3ELi1ELi2ELi3ELi1EEES3_S3_b": "ArcSegment::calc_arc_length",
    "_ZNKSt7__cxx1112basic_stringIcSt11char_traitsIcESaIcEE7compareEmmPKc": "std::string::compare",
    "_ZNSi5seekgESt4fposI11__mbstate_tE": "std::istream::seekg",
    "atan": "atan",
    "atof": "atof",
    "lrint": "lrint",
    "strstr": "strstr",
}
DROPPED = {
    "_ZN6Slic3r11GCodeReader12apply_configERKNS_18DynamicPrintConfigE",
    "_ZN6Slic3r11GCodeReader14parse_file_rawERKNSt7__cxx1112basic_stringIcSt11char_traitsIcESaIcEEESt8functionIFvRS0_PKcSC_EE",
    "_ZN6Slic3r11GCodeReader10parse_fileERKNSt7__cxx1112basic_stringIcSt11char_traitsIcESaIcEEESt8functionIFvRS0_RKNS0_9GCodeLineEEERSt6vectorImSaImEE",
}
COMMENT_FLAG = "_ZN6Slic3r11GCodeWriter18full_gcode_commentE"


def require_filters(symbols):
    defined = set(re.findall(r" T ([\w:]+)(?:\[abi:cxx11\])?\(", symbols))
    missing = sorted(set(ENTRIES) - defined)
    if missing:
        raise ValueError(f"missing export definitions: {missing}")


def symbols(path):
    # Keep linker spellings: distinct constructors may demangle identically.
    text = subprocess.check_output(["nm", "-gP", path], text=True)
    return parse(text)


def parse(text):
    table = {}
    for line in text.splitlines():
        name, kind, *_ = line.split()
        if name in table:
            raise ValueError(f"duplicate global symbol: {name}")
        table[name] = kind
    return table


def imports(table):
    return {(name, kind) for name, kind in table.items() if kind in ("U", "w", "v")}


def delta(before, after):
    """Classify by linker identity. Discarded references are not definitions."""
    original = imports(before)
    current = imports(after)
    resolved = set()
    dropped = set()
    for name, kind in original - current:
        if name not in after:
            dropped.add((name, kind))
        elif after[name] in ("T", "D"):
            resolved.add((name, after[name]))
        else:
            raise ValueError(f"missing strong definition: {name}")
    return resolved, dropped, current - original


def check_delta(resolved, dropped, introduced):
    if introduced != {(name, "U") for name in ADDED}:
        raise ValueError(f"unexpected new dependencies: {sorted(introduced)}")
    if dropped != {(name, "U") for name in DROPPED}:
        raise ValueError(f"unexpected discarded references: {sorted(dropped)}")
    data = {name for name, kind in resolved if kind == "D"}
    if data != {COMMENT_FLAG} or len(resolved) != 71:
        raise ValueError("expected 70 functions and the writer comment flag")


def references(path):
    # Exact raw relocation targets: e.g. atan2 is not a call to atan.
    text = subprocess.check_output(["objdump", "-r", path], text=True)
    return Counter(
        re.findall(r"^[0-9a-f]+\s+(R_AARCH64_\w+)\s+([^\s+-]+)", text, re.MULTILINE)
    )


def check_references(before, after):
    for kind, name in before:
        if name in DROPPED:
            raise ValueError(f"discarded a referenced reader entry: {kind} {name}")
    for name, label in ADDED.items():
        count = after["R_AARCH64_CALL26", name]
        if not count:
            raise ValueError(f"no retained call to new dependency: {label}")
        print(f"New reference: {label}, {count} retained calls")


def compare(control, candidate):
    resolved, dropped, introduced = delta(symbols(control), symbols(candidate))
    check_delta(resolved, dropped, introduced)
    check_references(references(control), references(candidate))
    print(
        f"Export filters: {len(resolved)} resolved, {len(dropped)} discarded, "
        f"{len(introduced)} newly undefined"
    )
