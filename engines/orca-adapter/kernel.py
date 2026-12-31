"""Verify the upstream checkout and the one permitted generated translation unit."""

import hashlib
import os
import sys
from pathlib import Path

# Full tree from the official 3c88cf76 archive in engines/orca/Dockerfile.
# Include bundled dependencies, presets, untracked additions and symlink targets.
TREE = "e8a3bc25a64b903afe134f951a40a6a708f27589a97140ff01466ed33e110803"
PATCHER = "f878dc3b8fb12a653959799a31f97cf556e5e3f471bd4a8d29bdc3d09b85c8da"
ARACHNE = "Arachne/SkeletalTrapezoidation.cpp"
WASM_COPY = "57a16d5c83f22992ea28f95b4c3aeddcec0391276779043393db4aedfae53152"


def tree_digest(root):
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            value = b"L" + os.readlink(path).encode()
        elif path.is_file():
            value = b"F" + hashlib.sha256(path.read_bytes()).digest()
        elif path.is_dir():
            continue
        else:
            raise ValueError(f"unexpected source entry: {path}")
        digest.update(path.relative_to(root).as_posix().encode() + b"\0" + value + b"\0")
    return digest.hexdigest()


def generated_files(root):
    if root.is_symlink():
        raise ValueError("unexpected symlink at generated kernel root")
    for path in root.rglob("*"):
        if path.is_symlink():
            raise ValueError("unexpected symlink in generated kernel sources")
        if not path.is_dir():
            yield path


def check_generated(build, wasm):
    # Muon's CMake patches a *copy*, not the checkout. On wasm32 only,
    # widen the vector size before subtracting one for an empty reverse loop.
    root = build / "libslic3r/patched"
    entries = list(generated_files(root))
    expected = [root / ARACHNE] if wasm else []
    if entries != expected:
        raise ValueError(f"unexpected generated kernel sources in {build}")
    if wasm and hashlib.sha256(entries[0].read_bytes()).hexdigest() != WASM_COPY:
        raise ValueError("unreviewed wasm32 compatibility change")


def verify(root, target):
    if tree_digest(root / "orca") != TREE:
        raise ValueError("Orca source tree differs from the pinned upstream archive")
    if target == "source":
        script = root / "engine/cmake/OrcaSourcePatches.cmake"
        if hashlib.sha256(script.read_bytes()).hexdigest() != PATCHER:
            raise ValueError("changed Muon source patcher")
    else:
        directory = {"wasm": "build", "native": "native-build"}[target]
        check_generated(root / directory, target == "wasm")
    print(f"Orca upstream {target}: {TREE}")


if __name__ == "__main__":
    verify(Path.cwd(), sys.argv[1])
