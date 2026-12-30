"""Build and inspect a relocatable ARM64 object. Never load or execute it."""

import hashlib
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).parent
OBJECT = Path("build/carbon.o")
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
BACKUP = ("save_object_mesh", "delete_object_mesh", "remove_backup")


def fixture():
    from fixtures import box, digest

    data = box(124)
    expected = json.loads((ROOT / "ECC.json").read_bytes())["inputs"]["black.stl"]
    if digest(data) != expected:
        raise ValueError("changed ECC04 box")
    Path("black.stl").write_bytes(data)


def inspect_symbols(symbols):
    defined = set(re.findall(r" T Slic3r::([\w:]+)\(", symbols))
    missing = sorted(set(ENTRIES) - defined)
    if missing or not re.search(r" T main$", symbols, re.MULTILINE):
        raise ValueError(f"missing Carbon link root or definitions: {missing}")
    forbidden = re.search(
        r"\b(?:wx[A-Z]\w*|Slic3r::(?:GUI::|Model::read_from_step|run_post_process_scripts|"
        r"_BBS_Backup_Manager::|PrinterNetwork)|sentry_|curl_easy_|elegoolink::|agora::)",
        symbols,
    )
    if forbidden:
        raise ValueError(f"review non-core symbol: {forbidden[0]}")


def check_backup_edges(unresolved, relocations):
    # An undefined symbol alone need not be called by any retained section.
    calls = Counter(re.findall(r"R_AARCH64_CALL26\s+Slic3r::(\w+)\(", relocations))
    for name in BACKUP:
        if not calls[name] or not any(
            s.startswith(f"Slic3r::{name}(") for s in unresolved
        ):
            raise ValueError(f"review changed backup boundary: {name}")
        print(f"Unresolved {name}: {calls[name]} retained call sites")


def report(symbols, relocations):
    inspect_symbols(symbols)
    unresolved = sorted(re.findall(r"^\s+U (.+)$", symbols, re.MULTILINE))
    check_backup_edges(unresolved, relocations)
    owners = Counter()
    for symbol in unresolved:
        match = re.match(r"Slic3r::(\w+)::", symbol)
        if match:
            owners[match[1]] += 1
    print(
        f"ECC04 NO-GO: {len(ENTRIES)} definitions, {len(unresolved)} undefined symbols"
    )
    print("Largest unresolved Slic3r groups:", owners.most_common(10))
    inventory = "".join(line + "\n" for line in unresolved).encode()
    print("Proposed SHA-256 (build only, not reviewed):")
    print(hashlib.sha256(inventory).hexdigest(), " undefined symbols")
    with OBJECT.open("rb") as candidate:
        print(hashlib.file_digest(candidate, "sha256").hexdigest(), " carbon.o")


def main():
    fixture()
    subprocess.run(["cmake", "-GNinja", "-S", str(ROOT), "-B", "build"], check=True)
    subprocess.run(["cmake", "--build", "build", "-j1"], check=True)
    header = subprocess.check_output(["readelf", "-h", OBJECT], text=True)
    if not re.search(r"Type:\s+REL ", header) or not re.search(
        r"Machine:\s+AArch64", header
    ):
        raise ValueError("expected an ARM64 relocatable object")
    report(
        subprocess.check_output(["nm", "-gC", OBJECT], text=True),
        subprocess.check_output(["objdump", "-rC", OBJECT], text=True),
    )


if __name__ == "__main__":
    main()
