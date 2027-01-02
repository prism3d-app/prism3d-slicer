"""Independently inspect the single synthetic mesh backup produced by the replay."""

from collections import Counter
from itertools import combinations, product
import re
import sys
from xml.etree import ElementTree as ET
from zipfile import ZipFile


NS = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}


def read_model(path):
    with ZipFile(path) as archive:
        members = [
            member for member in archive.infolist()
            if re.fullmatch(r"3D/Objects/object_[0-9]+\.model", member.filename)
        ]
        if len(members) != 1 or members[0].file_size > 64 * 1024:
            raise ValueError("expected one bounded object backup member")
        return ET.fromstring(archive.read(members[0]))  # Also checks the member's CRC.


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


def verify_archive(path):
    model = read_model(path)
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


if __name__ == "__main__":
    verify_archive(sys.argv[1])
    print("Verified mesh backup ZIP: 2 × 3 × 5 mm box, 8 vertices, 12 triangles")
