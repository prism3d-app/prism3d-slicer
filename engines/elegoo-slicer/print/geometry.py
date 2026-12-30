"""Track the Carbon geometry link separately from the reviewed export control."""

import hashlib
import subprocess
from collections import Counter

if __package__:
    from . import abi, filters
else:
    import abi
    import filters

# Only these former U entries acquire weak definitions in the geometry link.
# W: CALL26 counts; V: counts of each half of a GOT address pair (old, new).
WEAK = {
    "_ZN6Slic3r15BoundingBoxBaseIN5Eigen6MatrixIdLi2ELi1ELi2ELi2ELi1EEESt6vectorIS3_SaIS3_EEE5mergeERKS7_": (
        "W",
        3,
        3,
    ),
    "_ZN6Slic3r15BoundingBoxBaseIN5Eigen6MatrixIdLi2ELi1ELi2ELi2ELi1EEESt6vectorIS3_SaIS3_EEE6offsetEd": (
        "W",
        4,
        4,
    ),
    "_ZN6Slic3r15BoundingBoxBaseINS_5PointESt6vectorIS1_N3tbb6detail2d118scalable_allocatorIS1_EEEE5mergeERKS9_": (
        "W",
        2,
        5,
    ),
    "_ZN6Slic3r15BoundingBoxBaseINS_5PointESt6vectorIS1_N3tbb6detail2d118scalable_allocatorIS1_EEEE6offsetEd": (
        "W",
        4,
        4,
    ),
    "_ZN6Slic3r16BoundingBox3BaseIN5Eigen6MatrixIdLi3ELi1ELi2ELi3ELi1EEEE5mergeERKS3_": (
        "W",
        1,
        1,
    ),
    "_ZN6Slic3r16BoundingBox3BaseIN5Eigen6MatrixIdLi3ELi1ELi2ELi3ELi1EEEE5mergeERKS4_": (
        "W",
        3,
        3,
    ),
    "_ZN6Slic3r16BoundingBox3BaseIN5Eigen6MatrixIdLi3ELi1ELi2ELi3ELi1EEEE6offsetEd": (
        "W",
        1,
        1,
    ),
    "_ZNK6Slic3r15BoundingBoxBaseIN5Eigen6MatrixIdLi2ELi1ELi2ELi2ELi1EEESt6vectorIS3_SaIS3_EEE4sizeEv": (
        "W",
        6,
        6,
    ),
    "_ZNK6Slic3r15BoundingBoxBaseIN5Eigen6MatrixIdLi2ELi1ELi2ELi2ELi1EEESt6vectorIS3_SaIS3_EEE6centerEv": (
        "W",
        1,
        1,
    ),
    "_ZNK6Slic3r15BoundingBoxBaseINS_5PointESt6vectorIS1_N3tbb6detail2d118scalable_allocatorIS1_EEEE4sizeEv": (
        "W",
        8,
        8,
    ),
    "_ZNK6Slic3r16BoundingBox3BaseIN5Eigen6MatrixIdLi3ELi1ELi2ELi3ELi1EEEE4sizeEv": (
        "W",
        2,
        2,
    ),
    "_ZNK6Slic3r16BoundingBox3BaseIN5Eigen6MatrixIdLi3ELi1ELi2ELi3ELi1EEEE6centerEv": (
        "W",
        4,
        4,
    ),
    "_ZTVN6Slic3r7PolygonE": ("V", 6, 6),
    "_ZTVN6Slic3r8PolylineE": ("V", 6, 7),
    "_ZTVN6Slic3r9Polyline3E": ("V", 6, 6),
}
ADDED = {
    "_ZN6Slic3r23chain_clipper_polynodesERKSt6vectorINS_5PointEN3tbb6detail2d118scalable_allocatorIS1_EEERKS0_IPNS_10ClipperLib8PolyNodeENS5_ISC_EEE",
    "_ZN6Slic3r8Geometry10MedialAxis5buildEPSt6vectorINS_13ThickPolylineESaIS3_EE",
    "_ZN6Slic3r8Geometry10MedialAxisC1EddRKNS_9ExPolygonE",
    "_ZNSolsEl",
    "__cxa_throw_bad_array_new_length",
    "nearbyint",
    "nextafter",
}


def digest(entries):
    # Preserve raw overloads and the type of each definition or reference.
    data = "".join(f"{kind} {name}\n" for name, kind in sorted(entries))
    return hashlib.sha256(data.encode()).hexdigest()


def check_arc(resolved, before, after):
    if (filters.ARC_LENGTH, "T") not in resolved:
        raise ValueError("cooling arc length was not resolved by vendor code")
    call = ("R_AARCH64_CALL26", filters.ARC_LENGTH)
    if before[call] != 1 or after[call] != 1:
        raise ValueError("changed cooling arc length call")


def check_bindings(control, candidate):
    for name, (kind, _, _) in WEAK.items():
        if control.get(name) != "U" or candidate.get(name) != kind:
            raise ValueError(f"expected U -> {kind}: {name}")
    # Keep the general delta strict, including for all other templates.
    others = {name: kind for name, kind in control.items() if name not in WEAK}
    return abi.delta(others, candidate)


def check_weak_relocations(relocations, stage):
    expected = {}
    for name, (kind, old, new) in WEAK.items():
        count = old if stage == "export" else new
        if kind == "W":
            expected["R_AARCH64_CALL26", name] = count
        else:
            expected["R_AARCH64_ADR_GOT_PAGE", name] = count
            expected["R_AARCH64_LD64_GOT_LO12_NC", name] = count
    observed = {key: n for key, n in relocations.items() if key[1] in WEAK}
    if observed != expected:
        raise ValueError(f"changed {stage} weak-definition relocations")


def check_definitions(resolved, dropped, before, after):
    check_arc(resolved, before, after)
    if (
        digest(resolved)
        != "56faec99f8cc19fe85684c2c99aed0f00c3c4d59abd0b968200b8ab0676769f1"
    ):
        raise ValueError("changed geometry text definitions")
    if (
        digest(dropped)
        != "d1dceca9adb771884b044cb38c7d116e996d841ddf43403d0e4543e05ff93630"
    ):
        raise ValueError("changed geometry discards")
    abi.check_discarded(before, {name for name, _ in dropped})
    if any(not after["R_AARCH64_CALL26", name] for name, _ in resolved):
        raise ValueError("geometry definition without a call site")


def check_imports(introduced, after):
    if introduced != {(name, "U") for name in ADDED}:
        raise ValueError(f"changed geometry imports: {sorted(introduced)}")
    new_refs = {key: n for key, n in after.items() if key[1] in ADDED}
    if new_refs != {("R_AARCH64_CALL26", "nextafter"): 1}:
        raise ValueError(f"changed geometry import relocations: {new_refs}")


def report_new(entries, relocations):
    if not entries:
        return
    names = sorted(name for name, _ in entries)
    text = subprocess.check_output(
        ["c++filt"], input="\n".join(names) + "\n", text=True
    )
    counts = Counter()
    for (_, name), count in relocations.items():
        counts[name] += count
    for name, label in zip(names, text.splitlines(), strict=True):
        print(f"Geometry new: {label}, {counts[name]} retained relocations")


def compare(control, candidate):
    resolved, dropped, introduced = check_bindings(
        abi.symbols(control), abi.symbols(candidate)
    )
    before = abi.references(control)
    after = abi.references(candidate)
    check_weak_relocations(before, "export")
    check_weak_relocations(after, "geometry")
    check_definitions(resolved, dropped, before, after)
    check_imports(introduced, after)
    for name, (kind, old, new) in WEAK.items():
        unit = "calls" if kind == "W" else "GOT pairs"
        print(f"Geometry weak {kind}: {name}, {old} -> {new} {unit}")
    report_new(introduced, after)
    for label, entries in (
        ("strong text", resolved),
        ("weak functions", {(n, "W") for n, (k, _, _) in WEAK.items() if k == "W"}),
        ("weak objects", {(n, "V") for n, (k, _, _) in WEAK.items() if k == "V"}),
        ("discarded", dropped),
        ("introduced", introduced),
    ):
        print(f"Geometry {label}: {len(entries)}, SHA-256 {digest(entries)}")
