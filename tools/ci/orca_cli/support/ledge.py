"""Closed 3 mm cantilever, in bed coordinates. Zero normals as in #78."""

import struct
import sys
from pathlib import Path


def mesh() -> bytes:
    # Extrude the L in XZ from Y=27 to 37. The 16 mm ledge starts at Z=2.
    profile = [(33, 0), (41, 0), (41, 2), (57, 2), (57, 3), (33, 3)]
    vertices = [(x, y, z) for y in (27, 37) for x, z in profile]
    faces = [(0, 1, 2), (0, 2, 5), (2, 3, 4), (2, 4, 5)]
    faces += [(a + 6, c + 6, b + 6) for a, b, c in faces]
    for a in range(6):
        b = (a + 1) % 6
        faces.extend([(a, a + 6, b + 6), (a, b + 6, b)])
    return struct.pack("<80xI", len(faces)) + b"".join(
        struct.pack("<12x9f2x", *vertices[a], *vertices[b], *vertices[c])
        for a, b, c in faces
    )


if __name__ == "__main__":
    Path(sys.argv[1]).write_bytes(mesh())
