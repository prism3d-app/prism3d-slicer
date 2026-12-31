"""Build and inspect ARM64 partial links. Never load or execute the objects."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

if __package__:
    from . import backup, extrusion, filters, geometry, measure
else:
    import backup
    import extrusion
    import filters
    import geometry
    import measure

ROOT = Path(__file__).parent
OBJECT = Path("build/carbon.o")
ISOLATED = Path("build/isolated.o")
EXPORT = Path("build/export.o")
GEOMETRY = Path("build/geometry.o")
EXTRUSION = Path("build/extrusion.o")
# #152: reviewed ARM64 runs 52794079405 and 52794100356.
CONTROL = "4d966b7146870940cab040770f7b673f576f046b361d68ad65338de9f448eaf9"
INVENTORY = "3f19ca1ff62a7b180a840c04047c29adb8f2a71a795be959bc01430b58488459"
# #154: reviewed ARM64 runs 52798538376 and 52798559752.
ISOLATED_CONTROL = "127a9321c71cd5f9757cc5c1f5264ea0dba17710858b60a5cfc47bd4600b317d"
ISOLATED_INVENTORY = "caeffed189f120b2fb07206c17587e9a5c8e6935f4b5a324726637ef8347c27e"
# #156: reviewed ARM64 runs 52804462332 and 52804482959.
EXPORT_CONTROL = "7a3a15be89628b6243f5b10bdc5c3bb23a974919866f055bcfe6b2aae3359912"
EXPORT_INVENTORY = "a8d629f7ab23b5a9b22bc3e9e2f4b87fdd453e1225f039ecaf25112aa15f88c2"
# #160: reviewed ARM64 runs 52815509979 and 52815529494.
GEOMETRY_CONTROL = "e0f60c90e2348ed8973a2b781d449af21ecb61c71f36f6b76b01b8b8e08873c4"
GEOMETRY_INVENTORY = "6f3f29b1caba2e281a596a23a435391a72ea7086bd406ca84ef7f2344936016d"
# #162: reviewed ARM64 runs 52823193805 and 52823210964.
EXTRUSION_CONTROL = "6078af96504b945c22e26ecff06dfa9b04b41cf5f4e03a8ac8412549a7360c70"
EXTRUSION_INVENTORY = "568187ec0021a3fd405d268dc552f9fdf4e4942e63e86514a1b1d869adf9b7d5"
ENTRIES = (
    "PresetBundle::load_vendor_configs_from_json",
    "PresetBundle::full_config",
    "load_stl",
    "TriangleMesh::ReadSTLFile",
    "Model::add_object",
    "Model::update_print_volume_state",
    "Print::apply",
    "Print::validate",
    "Print::process",
    "PrintObject::slice",
    "PrintObject::make_perimeters",
    "PrintObject::infill",
    "Print::export_gcode",
    "GCode::do_export",
    "GCodeProcessor::finalize",
    "GCodeProcessor::process_elegoo_M6211",
)
BACKUP = {"save_object_mesh": 2, "delete_object_mesh": 1, "remove_backup": 1}
GUARDED_ENTRIES = (*ENTRIES, *BACKUP, backup.REFUSAL)
GUARDED_CALLS = {**BACKUP, backup.REFUSAL: 2}


def fixture():
    from fixtures import box, digest

    data = box(124)
    expected = json.loads((ROOT / "ECC.json").read_bytes())["inputs"]["black.stl"]
    if digest(data) != expected:
        raise ValueError("changed ECC04 box")
    Path("black.stl").write_bytes(data)


def inspect_symbols(symbols, required=ENTRIES):
    defined = set(re.findall(r" T Slic3r::([\w:]+)\(", symbols))
    missing = sorted(set(required) - defined)
    if missing or not re.search(r" T main$", symbols, re.MULTILINE):
        raise ValueError(f"missing Carbon link root or definitions: {missing}")
    forbidden = re.search(
        r"\b(?:wx[A-Z]\w*|Slic3r::(?:GUI::|Model::read_from_step|run_post_process_scripts|"
        r"PrinterNetwork)|_BBS_Backup_Manager|sentry_|curl_easy_|elegoolink::|agora::)",
        symbols,
    )
    if forbidden:
        raise ValueError(f"review non-core symbol: {forbidden[0]}")


def check_calls(relocations, expected):
    if "_BBS_Backup_Manager" in relocations:
        raise ValueError("unexpected manager relocation")
    calls = Counter(re.findall(r"R_AARCH64_CALL26\s+Slic3r::(\w+)\(", relocations))
    for name, count in expected.items():
        if calls[name] != count:
            raise ValueError(f"review changed backup boundary: {name}")
        print(f"{name}: {count} retained call sites")


def digests(path, unresolved):
    inventory = "".join(line + "\n" for line in unresolved).encode()
    with path.open("rb") as candidate:
        return (
            hashlib.file_digest(candidate, "sha256").hexdigest(),
            hashlib.sha256(inventory).hexdigest(),
        )


def report(path, unresolved, hashes):
    owners = Counter()
    for symbol in unresolved:
        match = re.match(r"Slic3r::(\w+)::", symbol)
        if match:
            owners[match[1]] += 1
    print(
        f"ECC04 {path.name} NO-GO: {len(ENTRIES)} lifecycle definitions, "
        f"{len(unresolved)} undefined symbols"
    )
    print("Largest unresolved Slic3r groups:", owners.most_common(10))
    obj, inventory = hashes
    print(inventory, " undefined symbols")
    print(f"{obj}  {path.name}")


def inspect_object(path, required, calls):
    header = subprocess.check_output(["readelf", "-h", path], text=True)
    if not re.search(r"Type:\s+REL ", header) or not re.search(
        r"Machine:\s+AArch64", header
    ):
        raise ValueError("expected an ARM64 relocatable object")
    symbols = subprocess.check_output(["nm", "-C", path], text=True)
    inspect_symbols(symbols, required)
    if path in (EXPORT, GEOMETRY, EXTRUSION):
        filters.require_filters(symbols)
    check_calls(subprocess.check_output(["objdump", "-rC", path], text=True), calls)
    return sorted(re.findall(r"^\s+U (.+)$", symbols, re.MULTILINE))


def check_isolation(original, isolated):
    hooks = {f"Slic3r::{name}" for name in BACKUP}
    if not hooks.issubset(s.partition("(")[0] for s in original):
        raise ValueError("missing unresolved backup hook in control")
    # Distinct ABI symbols can demangle to the same name. Keep multiplicities.
    remaining = [s for s in original if s.partition("(")[0] not in hooks]
    if "abort" not in remaining:
        remaining.append("abort")
    if sorted(remaining) != isolated:
        removed = Counter(remaining) - Counter(isolated)
        added = Counter(isolated) - Counter(remaining)
        raise ValueError(f"unexpected unresolved delta: {removed=}, {added=}")


def verify_controls():
    fixture()
    subprocess.run(["cmake", "-GNinja", "-S", str(ROOT), "-B", "build"], check=True)
    subprocess.run(["cmake", "--build", "build", "-j1"], check=True)
    original = inspect_object(OBJECT, ENTRIES, BACKUP)
    hashes = digests(OBJECT, original)
    if hashes != (CONTROL, INVENTORY):
        raise ValueError("unreviewed Carbon control")
    print("Verified control SHA-256:")
    report(OBJECT, original, hashes)
    backup.build_isolated()
    isolated = inspect_object(ISOLATED, GUARDED_ENTRIES, GUARDED_CALLS)
    check_isolation(original, isolated)
    hashes = digests(ISOLATED, isolated)
    if hashes != (ISOLATED_CONTROL, ISOLATED_INVENTORY):
        raise ValueError("unreviewed isolated control")
    print("Verified isolated SHA-256:")
    report(ISOLATED, isolated, hashes)


def verify_export():
    verify_controls()
    subprocess.run(
        ["cmake", "--build", "build", "-j1", "--target", "export_filters"], check=True
    )
    exported = inspect_object(EXPORT, GUARDED_ENTRIES, GUARDED_CALLS)
    filters.compare(ISOLATED, EXPORT)
    hashes = digests(EXPORT, exported)
    if hashes != (EXPORT_CONTROL, EXPORT_INVENTORY):
        raise ValueError("unreviewed export control")
    print("Verified export SHA-256:")
    report(EXPORT, exported, hashes)


def verify_geometry():
    verify_export()
    subprocess.run(
        ["cmake", "--build", "build", "-j1", "--target", "geometry"], check=True
    )
    unresolved = inspect_object(GEOMETRY, GUARDED_ENTRIES, GUARDED_CALLS)
    geometry.compare(EXPORT, GEOMETRY)
    hashes = digests(GEOMETRY, unresolved)
    if hashes != (GEOMETRY_CONTROL, GEOMETRY_INVENTORY):
        raise ValueError("unreviewed geometry control")
    print("Verified geometry SHA-256:")
    report(GEOMETRY, unresolved, hashes)


def checkpoint(stage, start):
    """Cumulative cgroup peak and current tmpfs use, not per-stage peaks."""
    elapsed = time.monotonic() - start
    try:
        peak = Path("/sys/fs/cgroup/memory.peak").read_text().strip()
    except OSError:
        peak = "unavailable"
    cpu = os.times()
    seconds = cpu.user + cpu.system + cpu.children_user + cpu.children_system
    print(
        f"{stage}: {elapsed:.1f}s elapsed, cgroup memory.peak={peak}, "
        f"tmpfs used={shutil.disk_usage('/tmp').used} bytes, CPU={seconds:.2f}s",
        flush=True,
    )
    return elapsed


def main():
    start = time.monotonic()
    verify_geometry()
    controls = checkpoint("Through geometry", start)
    # A fresh verifier reads the raw objects in this container's /tmp/build.
    subprocess.run([sys.executable, "-B", ROOT / "measure.py"], check=True)
    unresolved = inspect_object(EXTRUSION, GUARDED_ENTRIES, GUARDED_CALLS)
    extrusion.compare(GEOMETRY, EXTRUSION)
    hashes = digests(EXTRUSION, unresolved)
    if hashes != (EXTRUSION_CONTROL, EXTRUSION_INVENTORY):
        raise ValueError("unreviewed extrusion control")
    total = checkpoint("Through extrusion", start)
    print(f"Extrusion increment including inspection: {total - controls:.1f}s")
    print("Verified extrusion SHA-256:")
    report(EXTRUSION, unresolved, hashes)
    measure.report()
    checkpoint("Through raw input measurement", start)


if __name__ == "__main__":
    raise SystemExit("ELEGOO partial link retired; offline analysis only")
