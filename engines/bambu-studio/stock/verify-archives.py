"""Independently inspect the synthetic mesh backup and unsliced 3MF project."""

from collections import Counter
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


def read_object_mesh(archive):
    members = [
        member for member in archive.infolist()
        if re.fullmatch(r"3D/Objects/object_[0-9]+\.model", member.filename)
    ]
    if len(members) != 1 or members[0].file_size > 64 * 1024:
        raise ValueError("expected one bounded object mesh member")
    member = members[0]
    return "/" + member.filename, ET.fromstring(archive.read(member))


def verify_vertices(vertices):
    if len(vertices) != 8:
        raise ValueError("expected eight vertices")
    bounds = [(min(axis), max(axis)) for axis in zip(*vertices)]
    if [high - low for low, high in bounds] != [2, 3, 5]:
        raise ValueError("unexpected dimensions for the 2 × 3 × 5 mm box")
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


def verify_box_mesh(model):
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
    verify_vertices(vertices)
    verify_triangles(triangles, len(vertices))
    verify_box_surfaces(vertices, triangles)


def verify_backup(path):
    with ZipFile(path) as archive:
        _, mesh = read_object_mesh(archive)
        verify_box_mesh(mesh)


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


def verify_project_model(archive, mesh_path, mesh):
    model = ET.fromstring(archive.read(MAIN_MODEL))
    item = only(model.findall("m:build/m:item", NS), "build item")
    resource = only(model.findall("m:resources/m:object", NS), "project object")
    component = only(resource.findall("m:components/m:component", NS), "mesh component")
    mesh_object = only(mesh.findall("m:resources/m:object", NS), "mesh object")
    if resource.get("id") != item.get("objectid"):
        raise ValueError("build item does not reference the project object")
    if component.get(f"{{{PRODUCTION}}}path") != mesh_path or component.get("objectid") != mesh_object.get("id"):
        raise ValueError("project object does not reference the archived mesh")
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


def verify_project(path, profiles):
    with ZipFile(path) as archive:
        members = archive.infolist()
        if sum(m.file_size for m in members) > 1024 * 1024 or archive.testzip() is not None:
            raise ValueError("oversized or damaged project archive")
        archive.getinfo("[Content_Types].xml")
        if any(re.fullmatch(r"Metadata/plate_[0-9]+\.gcode(?:\.md5)?", m.filename) for m in members):
            raise ValueError("unsliced fixture contains a toolpath")
        mesh_path, mesh = read_object_mesh(archive)
        verify_box_mesh(mesh)
        verify_package_links(archive)
        verify_project_settings(archive, verify_project_model(archive, mesh_path, mesh), profiles)


if __name__ == "__main__":
    verify_backup(sys.argv[1])
    print("Verified mesh backup ZIP: 2 × 3 × 5 mm box, 8 vertices, 12 triangles")
    verify_project(sys.argv[2], Path(sys.argv[3]))
    print("Verified Bambu H3C project 3MF: one plate, linked box mesh and preset settings, no toolpath")
