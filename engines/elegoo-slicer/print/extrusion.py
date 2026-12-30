"""Compare the eight-unit extrusion link against the locked geometry object."""

from collections import Counter

if __package__:
    from . import abi
else:
    import abi

# Exact binding and (GOT pairs, ABS64, page-relative pairs) in each link.
DATA = {
    "SCALING_FACTOR": ("D", (168, 0, 0), (175, 0, 0)),
    "_ZN6Slic3r10ObjectBase9s_last_idE": ("B", (3, 0, 0), (3, 0, 0)),
    "_ZTIN6Slic3r13ExtrusionLoopE": ("V", (4, 1, 0), (5, 2, 0)),
    "_ZTIN6Slic3r13ExtrusionPathE": ("V", (4, 1, 0), (5, 2, 0)),
    "_ZTIN6Slic3r18ExtrusionMultiPathE": ("V", (3, 0, 0), (4, 1, 0)),
    "_ZTIN6Slic3r25ExtrusionEntityCollectionE": ("V", (3, 0, 0), (4, 1, 0)),
    "_ZTVN6Slic3r13ExtrusionLoopE": ("V", (4, 0, 0), (4, 0, 0)),
    "_ZTVN6Slic3r13ExtrusionPathE": ("V", (6, 0, 0), (6, 0, 1)),
    "_ZTVN6Slic3r18ExtrusionMultiPathE": ("V", (1, 0, 0), (1, 0, 3)),
    "_ZTVN6Slic3r25ExtrusionEntityCollectionE": ("V", (4, 0, 0), (4, 0, 0)),
}
INTRODUCED = {
    "_ZN6Slic3r3SVG11draw_legendERKNS_5PointEPKcS5_",
    "_ZN6Slic3r3SVG4drawERKNS_9ExPolygonENSt7__cxx1112basic_stringIcSt11char_traitsIcESaIcEEEf",
    "_ZN6Slic3r3SVG4openEPKcRKNS_11BoundingBoxElb",
    "_ZN6Slic3r3SVG5CloseEv",
    "_ZN6Slic3r3SVG9draw_textERKNS_5PointEPKcS5_i",
}
TEXT = "3122f7e929f24d9d39d61961c56573d0dde7c098e876820a947472a0770b049e"
OLD_REFS = "fb94e2ce26d46dbad23c5959b5eeb7b0434894911ad676a4400ec76ba715081a"
NEW_REFS = "1091b6aa338a7e5d4086093d44d1070995b59293c852694753d196c940c2be28"
DISCARDS = "abf5e50d1051b183f834d3f17deb165849763d5f55b80a2037b5fb69ed9f19e4"


def check_data(relocations, expected, stage):
    """Check both halves of each address pair and all absolute references."""
    wanted = Counter()
    for name, (got, absolute, relative) in expected.items():
        wanted["R_AARCH64_ADR_GOT_PAGE", name] = got
        wanted["R_AARCH64_LD64_GOT_LO12_NC", name] = got
        wanted["R_AARCH64_ABS64", name] = absolute
        wanted["R_AARCH64_ADR_PREL_PG_HI21", name] = relative
        wanted["R_AARCH64_ADD_ABS_LO12_NC", name] = relative
    observed = Counter({key: n for key, n in relocations.items() if key[1] in expected})
    if observed != wanted:
        raise ValueError(
            f"changed {stage} data references: {wanted - observed}, {observed - wanted}"
        )


def text_references(entries, relocations):
    """Bind the exact raw name to the relocation kind and count."""
    names = {name for name, _ in entries}
    return {
        (name, f"{kind}:{count}")
        for (kind, name), count in relocations.items()
        if name in names
    }


def check_text(entries, before, after):
    if abi.digest(entries) != TEXT:
        raise ValueError("changed extrusion text definitions")
    # Four loop methods are referenced only by address, not by direct calls.
    if abi.digest(text_references(entries, before)) != OLD_REFS:
        raise ValueError("changed geometry references to extrusion functions")
    if abi.digest(text_references(entries, after)) != NEW_REFS:
        raise ValueError("changed extrusion function references")


def check_other(dropped, introduced, before, after):
    if abi.digest(dropped) != DISCARDS:
        raise ValueError("changed extrusion discards")
    abi.check_discarded(before, {name for name, _ in dropped})
    if introduced != {(name, "U") for name in INTRODUCED}:
        raise ValueError(f"changed extrusion imports: {sorted(introduced)}")
    if any(name in INTRODUCED for _, name in after):
        raise ValueError("retained SVG reference")


def compare(control, candidate):
    bindings = {name: kind for name, (kind, _, _) in DATA.items()}
    text, dropped, introduced = abi.delta_with_bindings(
        abi.symbols(control), abi.symbols(candidate), bindings
    )
    before = abi.references(control)
    after = abi.references(candidate)
    check_data(before, {n: old for n, (_, old, _) in DATA.items()}, "geometry")
    check_data(after, {n: new for n, (_, _, new) in DATA.items()}, "extrusion")
    check_text(text, before, after)
    check_other(dropped, introduced, before, after)
    for name, (kind, old, new) in DATA.items():
        print(f"Extrusion {kind} {name}: GOT/ABS64/page-relative {old} -> {new}")
    abi.report_new("Extrusion", introduced, after)
    print(
        f"Extrusion: {len(text)} strong functions (77 -> 85 calls, 5 -> 12 ABS64), "
        f"2 strong data, 8 weak objects, {len(dropped)} discarded, "
        f"{len(introduced)} new undefined without retained relocations"
    )
