"""Check the frozen Orca port inputs before each offline patch step."""

import hashlib
import os
import subprocess
import sys
from pathlib import Path

# BuildKit checks the full archives. Pin the extracted release and attribution
# separately so a source refresh cannot silently replace these records.
MUON = {
    "LICENSE": "57c8ff33c9c0cfc3ef00e650a1cc910d7ee479a8bc509f6c9209a7c2a11399d6",
    "NOTICE": "47d74fd64af4e689f984d86e440b1dc7a63198a6a5a6cbc6e98be40b1b5951bc",
    "THIRD-PARTY-NOTICES.md": "de55c04a6156ae933a2219e3accc5a11149cfd4206d4fab74b03df48920f8fc6",
    "engine/PATCHES.md": "1f3035b8367668e9d5cd64adf273b1b5c51c25a4587c89db9b7151429cdbb75f",
}
ORCA = {
    "orca/version.inc": "b0c9af54cd62ab90eec46d37aebc954702df17aaf4eb83d18c98f7529d3054e6",
    "orca/LICENSE.txt": "57c8ff33c9c0cfc3ef00e650a1cc910d7ee479a8bc509f6c9209a7c2a11399d6",
    "orca/README.md": "aa2075edeeb946dbe738f26b879ad6f73e6e2ffb580f5b45094d2a59845dfe6a",
}

# Predecessor, patch digest and required source records. Fine and native are sibling builds,
# never inputs to one another. See docs/orca-wasm-smoke.md for the rationale.
PATCHES = {
    "deps.patch": (
        None,
        "7385d33c52d59720ec4236b525a13c1682706cf23ac78b447fcfb57088d4259e",
        MUON,
    ),
    "core.patch": (
        "deps.patch",
        "dbd957b3e0068dc3470aeef5aaf034b835f8f17343de8cc23dc3d657d77e79c9",
        ORCA,
    ),
    "u1.patch": (
        "core.patch",
        "849324311341e427d0245119c731d6cccaa3ce63124ff2a7a9e8acd93b5837e6",
        {},
    ),
    "fine.patch": (
        "u1.patch",
        "7cbab25934eb833eb228ca5abd2a71a892c9b3680e40a0e8f31006502dcbb083",
        {},
    ),
    "native/dependencies.patch": (
        "u1.patch",
        "90427a9066fa327be2a332630a121fa9ee5caa650710ebe8dda63524605a0335",
        {},
    ),
}


def verified(path: Path, expected: str) -> bytes:
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Unexpected build input digest: {path}")
    return data


def apply_exact(root: Path, data: bytes) -> None:
    # These historical diffs include zero-context hunks. Git requires every
    # supplied line to match but can still relocate a hunk. Reject that before
    # writing anything, using the pinned SDK's C-locale diagnostics.
    command = ["git", "-c", "apply.ignoreWhitespace=no", "apply", "--unidiff-zero"]
    check = subprocess.run(
        [*command, "--check", "--verbose"],
        cwd=root,
        input=data,
        env={**os.environ, "LC_ALL": "C"},
        stderr=subprocess.PIPE,
        check=False,
    )
    lines = check.stderr.splitlines()
    if (
        check.returncode
        or not lines
        or any(not line.startswith(b"Checking patch ") for line in lines)
    ):
        raise ValueError(
            f"Patch does not apply exactly:\n{check.stderr.decode(errors='replace')}"
        )
    subprocess.run(command, cwd=root, input=data, check=True)


def apply(root: Path, name: str) -> None:
    previous, digest, records = PATCHES[name]
    marker = root / ".last-patch"
    actual = marker.read_text() if marker.exists() else None
    if actual != previous:
        raise ValueError(
            f"Unexpected patch order: {name} after {actual}, expected {previous}"
        )
    for path, pin in records.items():
        verified(root / path, pin)
    apply_exact(root, verified(root / name, digest))
    marker.write_text(name)


if __name__ == "__main__":
    apply(Path.cwd(), sys.argv[1])
