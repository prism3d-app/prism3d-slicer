"""Measure the ABI dependency delta separately from the demangled inventory."""

import re

if __package__:
    from . import abi
else:
    import abi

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
ARC_LENGTH = "_ZN6Slic3r10ArcSegment15calc_arc_lengthEN5Eigen6MatrixIfLi3ELi1ELi2ELi3ELi1EEES3_S3_b"
ADDED = {
    ARC_LENGTH: "ArcSegment::calc_arc_length",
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


def check_delta(resolved, dropped, introduced):
    if introduced != {(name, "U") for name in ADDED}:
        raise ValueError(f"unexpected new dependencies: {sorted(introduced)}")
    if dropped != {(name, "U") for name in DROPPED}:
        raise ValueError(f"unexpected discarded references: {sorted(dropped)}")
    data = {name for name, kind in resolved if kind == "D"}
    if data != {COMMENT_FLAG} or len(resolved) != 71:
        raise ValueError("expected 70 functions and the writer comment flag")


def check_references(before, after):
    abi.check_discarded(before, DROPPED)
    for name, label in ADDED.items():
        count = after["R_AARCH64_CALL26", name]
        if not count:
            raise ValueError(f"no retained call to new dependency: {label}")
        print(f"New reference: {label}, {count} retained calls")


def compare(control, candidate):
    resolved, dropped, introduced = abi.delta(
        abi.symbols(control), abi.symbols(candidate)
    )
    check_delta(resolved, dropped, introduced)
    check_references(abi.references(control), abi.references(candidate))
    print(
        f"Export filters: {len(resolved)} resolved, {len(dropped)} discarded, "
        f"{len(introduced)} newly undefined"
    )
