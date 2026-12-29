"""Check the frozen native export against Prism3D #1638, not against a worker."""

import hashlib
import sys
from pathlib import Path

REFERENCE = Path(__file__).with_name("reference.sha256")
SETTINGS = "b92e016e83cf40512c19340e0eb6d49621ef4c2334b243f9dda462658f6e4f06"
EFFECTIVE = "5bf488a4e58b6a34517fe9d023510bb5cdc25f3749d418ebff8bf079513bef8d"
MESHES = {
    "original": "6492ede3e3540b7cbcb50d44c4c332e7249fdb2dd914b11ed0361eb61c433cd3",
    "moved": "e29c854f4635a1cbbf0d3ff630d7562cd2f7919977bb9ffb4113cd2d36cf2437",
}
COMMANDS = {
    "original": "abdb2460c39bc70756d7b7bb2b90e1bd1d005e5e9feab006ade11897281b9e21",
    "moved": "3724b9898e556a59156598ebbe9af8f5d0ac837757f3e169786450f7ecdc0950",
}


def check(data: bytes, expected: str, name: str) -> None:
    actual = hashlib.sha256(data).hexdigest()
    if actual != expected:
        raise ValueError(f"Unexpected native {name} digest: {actual}")


def verify(directory: Path) -> None:
    if (directory / "native.sha256").read_bytes() != REFERENCE.read_bytes():
        raise ValueError("Unexpected native reference identity")
    for name, mesh in MESHES.items():
        check((directory / f"{name}.stl").read_bytes(), mesh, f"{name}.stl")
        check((directory / f"{name}.json").read_bytes(), SETTINGS, f"{name}.json")

        # Match the app proof's stock.ts and comparison.proof.ts: raw G-code
        # has a timestamp. Pin the config lines and ordered commands separately.
        lines = (directory / f"{name}.gcode").read_bytes().split(b"\n")
        start = lines.index(b"; CONFIG_BLOCK_START")
        end = lines.index(b"; CONFIG_BLOCK_END")
        check(b"\n".join(lines[start + 1 : end]), EFFECTIVE, f"{name} config")
        commands = (line.partition(b";")[0].strip() for line in lines)
        check(b"\n".join(filter(None, commands)), COMMANDS[name], f"{name} commands")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
