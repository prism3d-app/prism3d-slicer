"""Independently inspect the synthetic H3C backup, projects and toolpath."""

from collections import Counter
from base64 import b64decode
from hashlib import md5, sha256
from io import BytesIO
from itertools import combinations, product
import json
from pathlib import Path
import re
import sys
from xml.etree import ElementTree as ET
from zipfile import ZipFile


NS = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}
PRODUCTION = "http://schemas.microsoft.com/3dmanufacturing/production/2015/06"
MAIN_MODEL = "3D/3dmodel.model"
GCODE = "Metadata/plate_1.gcode"
H3C_ORIGIN = (128, 132, 0)
H3C_BOX = (8, 8, 1)


def read_object_mesh(archive):
    members = [
        member for member in archive.infolist()
        if re.fullmatch(r"3D/Objects/object_[0-9]+\.model", member.filename)
    ]
    if len(members) != 1 or members[0].file_size > 64 * 1024:
        raise ValueError("expected one bounded object mesh member")
    member = members[0]
    return "/" + member.filename, ET.fromstring(archive.read(member))


def verify_vertices(vertices, dimensions):
    if len(vertices) != 8:
        raise ValueError("expected eight vertices")
    bounds = [(min(axis), max(axis)) for axis in zip(*vertices)]
    if tuple(high - low for low, high in bounds) != dimensions:
        raise ValueError(f"unexpected dimensions for the {dimensions} mm box")
    if set(vertices) != set(product(*bounds)):
        raise ValueError("vertices do not occupy the eight corners of the box")


def verify_triangles(triangles, vertex_count):
    faces = {tuple(sorted(face)) for face in triangles}
    if len(triangles) != 12 or len(faces) != 12:
        raise ValueError("expected twelve unique triangles")
    valid_indices = set(range(vertex_count))
    if any(len(set(face)) != 3 or not set(face) <= valid_indices for face in faces):
        raise ValueError("triangle references invalid vertices")
    edges = Counter(edge for face in faces for edge in combinations(face, 2))
    if set(edges.values()) != {2}:
        raise ValueError("each mesh edge must be shared by exactly two triangles")


def verify_box_surfaces(vertices, triangles):
    planes = Counter()
    for face in triangles:
        corners = [vertices[index] for index in face]
        for axis, coordinates in enumerate(zip(*corners)):
            if len(set(coordinates)) == 1:
                planes[axis, coordinates[0]] += 1
    if len(planes) != 6 or set(planes.values()) != {2}:
        raise ValueError("expected two triangles on each of the six box faces")


def verify_box_mesh(model, dimensions):
    meshes = model.findall(".//m:mesh", NS)
    if model.get("unit") != "millimeter" or len(meshes) != 1:
        raise ValueError("expected one mesh in millimeters")
    vertices = [
        tuple(float(vertex.attrib[axis]) for axis in ("x", "y", "z"))
        for vertex in meshes[0].findall("m:vertices/m:vertex", NS)
    ]
    triangles = [
        tuple(int(face.attrib[index]) for index in ("v1", "v2", "v3"))
        for face in meshes[0].findall("m:triangles/m:triangle", NS)
    ]
    verify_vertices(vertices, dimensions)
    verify_triangles(triangles, len(vertices))
    verify_box_surfaces(vertices, triangles)
    return tuple(map(min, zip(*vertices)))


def verify_backup(path):
    with ZipFile(path) as archive:
        _, mesh = read_object_mesh(archive)
        verify_box_mesh(mesh, (2, 3, 5))


def only(items, description):
    if len(items) != 1:
        raise ValueError(f"expected one {description}")
    return items[0]


def verify_package_links(archive):
    relations = ET.fromstring(archive.read("_rels/.rels"))
    for relation in relations:
        archive.getinfo(relation.attrib["Target"].removeprefix("/"))
    model_links = [r for r in relations if (r.get("Type") or "").endswith("/3dmodel")]
    if only(model_links, "model relationship").get("Target") != "/" + MAIN_MODEL:
        raise ValueError("package does not reference the main 3MF model")
    for name in ("Metadata/plate_1.png", "Metadata/plate_1_small.png"):
        if not archive.read(name).startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("invalid project thumbnail")


def translation(node):
    transform = tuple(map(float, node.attrib["transform"].split()))
    if len(transform) != 12 or transform[:9] != (1, 0, 0, 0, 1, 0, 0, 0, 1):
        raise ValueError("expected a translation-only 3MF transform")
    return transform[9:]


def verify_world_origin(item, component, mesh_origin, expected):
    if tuple(map(sum, zip(translation(item), translation(component), mesh_origin))) != expected:
        raise ValueError("project mesh lost the requested world-space placement")


def verify_project_model(archive, mesh_path, mesh, dimensions, origin=None):
    mesh_origin = verify_box_mesh(mesh, dimensions)
    model = ET.fromstring(archive.read(MAIN_MODEL))
    item = only(model.findall("m:build/m:item", NS), "build item")
    resource = only(model.findall("m:resources/m:object", NS), "project object")
    component = only(resource.findall("m:components/m:component", NS), "mesh component")
    mesh_object = only(mesh.findall("m:resources/m:object", NS), "mesh object")
    if resource.get("id") != item.get("objectid"):
        raise ValueError("build item does not reference the project object")
    if component.get(f"{{{PRODUCTION}}}path") != mesh_path or component.get("objectid") != mesh_object.get("id"):
        raise ValueError("project object does not reference the archived mesh")
    if origin is not None:
        verify_world_origin(item, component, mesh_origin, origin)
    return resource.attrib["id"]


def verify_preset_identity(config, profiles):
    machine = json.loads((profiles / "machine.json").read_bytes())
    process = json.loads((profiles / "process.json").read_bytes())
    filament = json.loads((profiles / "basic.json").read_bytes())
    expected = {
        "printer_model": "Bambu Lab H3C",
        "printer_settings_id": machine["name"],
        "print_settings_id": process["name"],
        "filament_settings_id": [filament["name"]],
        "filament_ids": [filament["filament_id"]],
        "filament_type": filament["filament_type"],
        "nozzle_diameter": ["0.4"],
        "layer_height": process["layer_height"],
        "cooling_slowdown_logic": ["uniform_cooling"],
    }
    for key, value in expected.items():
        if config.get(key) != value:
            raise ValueError(f"H3C project setting did not round-trip: {key}")


def verify_project_settings(archive, object_id, profiles):
    config = json.loads(archive.read("Metadata/project_settings.config"))
    verify_preset_identity(config, profiles)
    settings = ET.fromstring(archive.read("Metadata/model_settings.config"))
    plate = only(settings.findall("plate"), "plate")
    plate_id = only(plate.findall("metadata[@key='plater_id']"), "plate ID")
    if plate_id.get("value") != "1":
        raise ValueError("expected the first plate")
    instance = only(plate.findall("model_instance"), "plate model instance")
    reference = only(instance.findall("metadata[@key='object_id']"), "plate object reference")
    if reference.get("value") != object_id:
        raise ValueError("plate does not reference the project object")
    return plate


def verify_project(archive, profiles, dimensions, origin=None):
    if sum(m.file_size for m in archive.infolist()) > 1024 * 1024 or archive.testzip() is not None:
        raise ValueError("oversized or damaged project archive")
    archive.getinfo("[Content_Types].xml")
    mesh_path, mesh = read_object_mesh(archive)
    verify_package_links(archive)
    return verify_project_settings(
        archive, verify_project_model(archive, mesh_path, mesh, dimensions, origin), profiles
    )


def verify_unsliced(path, profiles):
    with ZipFile(path) as archive:
        verify_project(archive, profiles, (2, 3, 5))
        if any(re.fullmatch(r"Metadata/plate_[0-9]+\.gcode(?:\.md5)?", name) for name in archive.namelist()):
            raise ValueError("unsliced fixture contains a toolpath")


def verify_toolpath(archive, raw):
    members = [name for name in archive.namelist() if name.endswith(".gcode")]
    if members != [GCODE] or archive.read(GCODE) != raw:
        raise ValueError("3MF does not contain the exact generated toolpath")
    checksum = md5(raw, usedforsecurity=False).hexdigest().upper().encode()
    if archive.read(GCODE + ".md5") != checksum:
        raise ValueError("invalid packaged G-code checksum")
    if raw.splitlines().count(b"; CHANGE_LAYER") != 5:
        raise ValueError("expected five stock layer changes")
    xy_extrusions = re.findall(rb"^G1 (?=[^\r\n;]*[XY]-?\d)[^\r\n;]* E(\d*\.?\d+)", raw, re.MULTILINE)
    if not any(float(amount) > 0 for amount in xy_extrusions):
        raise ValueError("toolpath has no extruding XY moves")


def verify_slice_info(archive, project_plate):
    gcode_ref = only(project_plate.findall("metadata[@key='gcode_file']"), "plate G-code reference")
    if gcode_ref.attrib["value"] != GCODE:
        raise ValueError("project plate does not reference the generated G-code")
    info = ET.fromstring(archive.read("Metadata/slice_info.config"))
    plate = only(info.findall("plate"), "sliced plate")
    fields = {item.attrib["key"]: item.attrib["value"] for item in plate.findall("metadata")}
    if fields["index"] != "1" or fields["printer_model_id"] != "N10" or fields["outside"] != "false":
        raise ValueError("invalid H3C slice information")
    filament = only(plate.findall("filament"), "filament used by the slice")
    if filament.get("type") != "PLA" or float(filament.attrib["used_g"]) <= 0:
        raise ValueError("invalid PLA usage")


def verify_factory_rack(archive, profiles):
    machine = json.loads((profiles / "machine.json").read_bytes())
    project = json.loads(archive.read("Metadata/project_settings.config"))
    volume_types = machine["default_nozzle_volume_type"]
    expected = {
        "extruder_nozzle_count": machine["extruder_max_nozzle_count"],
        "extruder_nozzle_diameter": machine["nozzle_diameter"] * len(volume_types),
        "extruder_nozzle_volume_type": volume_types,
        "extruder_nozzle_slot": [],
        "ams_nozzle_idx": ["-1"],
        "flush_volumes_matrix": ["0"],
    }
    for key, value in expected.items():
        if project.get(key) != value:
            raise ValueError(f"H3C factory rack did not round-trip: {key}")


def verify_sliced(project, raw, profiles):
    with ZipFile(project) as archive:
        plate = verify_project(archive, profiles, H3C_BOX, H3C_ORIGIN)
        verify_toolpath(archive, raw)
        verify_slice_info(archive, plate)
        verify_factory_rack(archive, profiles)
    print(f"Verified Bambu H3C sliced 3MF: 5 layers, {len(raw)} toolpath bytes, SHA-256 {sha256(raw).hexdigest()}")


def verify_chromium(capture, profiles, sdk):
    if capture.stat().st_size > 6 * 1024 * 1024:
        raise ValueError("oversized Chromium capture")
    report = json.loads(capture.read_bytes())
    archive = b64decode(report["archive"], validate=True)
    raw = b64decode(report["gcode"], validate=True)
    if max(len(archive), len(raw)) > 2 * 1024 * 1024:
        raise ValueError("oversized Chromium artifact")
    if sdk:
        x, y, z = H3C_ORIGIN
        if report["transform"] != [1, 0, 0, x, 0, 1, 0, y, 0, 0, 1, z]:
            raise ValueError("expected the pinned SDK fixture transform")
    verify_sliced(BytesIO(archive), raw, profiles)
    print(f"Offline Chromium {report['chromium']}, WASM SHA-256 {report['wasmSha256']}")


if __name__ == "__main__":
    mode, *paths = sys.argv[1:]
    if mode == "backup":
        first, second, profiles = paths
        verify_backup(first)
        print("Verified mesh backup ZIP: 2 × 3 × 5 mm box, 8 vertices, 12 triangles")
        verify_unsliced(second, Path(profiles))
        print("Verified Bambu H3C project 3MF: one plate, linked box mesh and preset settings, no toolpath")
    elif mode == "slice":
        first, second, profiles = paths
        verify_sliced(first, Path(second).read_bytes(), Path(profiles))
    elif mode in ("chromium", "sdk"):
        capture, profiles = map(Path, paths)
        verify_chromium(capture, profiles, mode == "sdk")
    else:
        raise SystemExit("unknown Bambu archive verification mode")
