"""Read only the locally generated one-plate archives. Never extract a project."""

import hashlib
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile

COMMANDS = {
    "source": "ac02f3b3f2decbbf7e698ccf0a04c463a9cfb41df2997592aa661690d5365dea",
    "single": "bb54bc2f1d3485ba85ab1f98dfdcc2fedd4e3d6ca66675ce753efaca38f44f61",
    "pair": "d9df19ef00b61e6a90048767f63ec62bb83669a740abbcf6ef308067cd75e0eb",
    "retarget": "682d6ea43459d5f4fa5a4c90c6db75553c8c6e60a79911fe4a945873de9a4819",
}
GCODE = "Metadata/plate_1.gcode"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def check_members(archive, count):
    expected = {
        "[Content_Types].xml",
        "_rels/.rels",
        "3D/3dmodel.model",
        "3D/_rels/3dmodel.model.rels",
        "Metadata/plate_1.json",
        "Metadata/project_settings.config",
        GCODE,
        GCODE + ".md5",
        "Metadata/_rels/model_settings.config.rels",
        "Metadata/model_settings.config",
        "Metadata/cut_information.xml",
        "Metadata/slice_info.config",
        "Metadata/filament_sequence.json",
        *(f"3D/Objects/object_{i + 1}.model" for i in range(count)),
    }
    require(sorted(archive.namelist()) == sorted(expected), "Unexpected 3MF inventory")
    require(sum(m.file_size for m in archive.infolist()) <= 2**20, "Oversized members")
    require(archive.testzip() is None, "Damaged member")


def metadata(node):
    rows = node.findall("metadata[@key]")
    fields = {r.get("key"): r.get("value") for r in rows}
    require(len(rows) == len(fields), "Duplicate field")
    return fields


def check_identity(archive, model, version, ids, colors):
    root = ET.fromstring(archive.read("3D/3dmodel.model"))
    app = root.findtext("{*}metadata[@name='Application']")
    require(app == "BambuStudio-" + version, "Unexpected producer")
    info = ET.fromstring(archive.read("Metadata/slice_info.config"))
    (plate,) = info.findall("plate")
    data = metadata(plate)
    require(data["index"] == "1" and data["outside"] == "false", "Invalid plate")
    require(data["printer_model_id"] == model, "Wrong model")
    mapping = " ".join(["1"] * len(ids))
    require(data["filament_maps"] == mapping, "Wrong filament map")
    slots = [
        (f.get("id"), f.get("tray_info_idx"), f.get("color"))
        for f in plate.findall("filament")
    ]
    expected = [(str(i + 1), fid, colors[i]) for i, fid in enumerate(ids)]
    require(slots == expected, "Wrong material order")
    settings = ET.fromstring(archive.read("Metadata/model_settings.config"))
    (project_plate,) = settings.findall("plate")
    fields = metadata(project_plate)
    require(
        fields["plater_id"] == "1" and fields["gcode_file"] == GCODE, "Wrong toolpath"
    )
    require(fields["filament_maps"] == mapping, "Wrong project map")
    assignments = [metadata(obj)["extruder"] for obj in settings.findall("object")]
    require(assignments == [s[0] for s in slots], "Wrong part mapping")
    return data


def check_config(archive, expected):
    project = json.loads(archive.read("Metadata/project_settings.config"))
    exported = json.loads(Path("export.json").read_bytes())
    for key, value in expected.items():
        require(project[key] == exported[key] == value, f"Unexpected {key}")


def check_sequence(sequence, pair):
    expected = {
        "sequence": [1, 2] * 3 if pair else [1],
        "nozzle_sequence": [1, 0] * 3 if pair else [0],
        "optimal_assignment": [0, 0] if pair else [0],
    }
    require(sequence == expected, "Wrong filament or nozzle sequence")


def check_commands(archive, mode):
    gcode = archive.read(GCODE)
    require(gcode == Path("plate_1.gcode").read_bytes(), "Changed embedded G-code")
    require(b"; Legal and Compliance Notice" in gcode, "Missing upstream notice")
    # Match the upstream format's sidecar for interoperability only.
    checksum = hashlib.md5(gcode, usedforsecurity=False).hexdigest().upper()
    require(archive.read(GCODE + ".md5").decode() == checksum, "Wrong 3MF checksum")
    lines = (line.partition(b";")[0].strip() for line in gcode.splitlines())
    commands = b"\n".join(line for line in lines if line)
    fingerprint = hashlib.sha256(commands).hexdigest()
    require(fingerprint == COMMANDS[mode], "Unreviewed commands")
    return re.findall(r"^T\d+\b", commands.decode(), re.MULTILINE)


def inspect(mode, model, expected):
    ids = expected["filament_ids"]
    result = json.loads(Path("result.json").read_bytes())
    (receipt,) = result["sliced_plates"]
    require(result["return_code"] == 0 and receipt["id"] == 1, "Failed slice")
    require(not receipt["warning_message"], "Unexpected plate warning")
    require(receipt["triangle_count"] == 12 * len(ids), "Wrong geometry")
    require([r["filament_id"] for r in receipt["filaments"]] == ids, "Wrong receipt")
    require(0 < Path("plate.3mf").stat().st_size <= 512 * 1024, "Archive size")
    with ZipFile("plate.3mf") as archive:
        check_members(archive, len(ids))
        data = check_identity(
            archive, model, expected["version"], ids, expected["filament_colour"]
        )
        check_config(archive, expected)
        tools = check_commands(archive, mode)
        sequence = json.loads(archive.read("Metadata/filament_sequence.json"))[
            "plate_1"
        ]
        check_sequence(sequence, len(ids) == 2)
    return {
        "model": model,
        "slots": ids,
        "sequence": sequence,
        "tools": tools,
        "seconds": int(data["prediction"]),
        "grams": float(data["weight"]),
        "commands": COMMANDS[mode],
    }
