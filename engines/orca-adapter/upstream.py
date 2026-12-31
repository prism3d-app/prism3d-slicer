"""Stage only reviewed build infrastructure, never the old experiment chain."""

import sys
from pathlib import Path

from engines.orca.inputs import verified
from qualification.comparisons import gate, provenance

from . import amd64

HERE = Path("engines/orca-adapter")
TARGETS = {
    "linux/arm64": ("aarch64", "AArch64"),
    "linux/amd64": ("x86_64", "Advanced Micro Devices X86-64"),
}
NATIVE_FILES = (
    "engine/reference.cpp", "engine/bridge/cli_config.cpp", "engine/CMakeLists.txt",
    "native-build/build.ninja", "/resources/catalog.json", "native-build/reference",
)
CATALOG = "d04138d38e554d050c06930bb4b000fb68e9c0d7565fc11d7a1426b6eb3e2e9c"
MOUNT = "--mount=type=bind,from=deps,source=/work/orca,target=/work/orca,readonly"
BRIDGE = provenance.CLI / "candidate"
# Compatibility setup is pinned in engines/orca/inputs.py. These are the
# only further diffs; all target bridge/driver files, never the engine.
PATCHES = {
    BRIDGE / "initialize.patch": "e92a5b9e9d39ce8e1dd8fa3a6ee5b0f7408fd603b6947e1527bccc21246d5dcf",
    BRIDGE / "metadata.patch": "47e5aee16c716824bfcebb882190574b966b4ca88bb6cdea1389b3395cfafe51",
    HERE / "resolved.patch": "60af0048fc885199b00fe934422e4d13ea59252dd1f7c0d11dd7ab4eb4c248f8",
    HERE / "session.patch": "7a5866948e5e4f7068823d80405d500c5b9a6da602eb0f51487d024329462538",
    HERE / "reference.patch": "63668ff9bdb0cfcaf71a3fccaaf1b3de22d8e8eef81b528ea6ccf78b5ebe4ad6",
}


def native_stages(source, platform, root):
    machine, elf = TARGETS[platform]
    cmake = verified(
        provenance.ENGINE / "native/CMakeLists.txt",
        "ba2e0b8f5dd4871017ce1a3e3d880d1b937c79093109012d9b539ba75b477b82",
    ).decode()
    # Use the native compiler's arithmetic, not a switch selected by output.
    cmake = cmake.replace(" -ffp-contract=off", "")
    cmake = cmake.replace('"aarch64"', f'"{machine}"').replace("Linux arm64", platform)
    (root / "CMakeLists.txt").write_text(cmake)
    native = source[source.index("FROM smoke AS native-deps"):source.index("COPY native/reference.sha256")]
    native = native.replace("FROM smoke AS native-deps", "FROM plate-inputs AS native-deps")
    native = native.replace("--target=aarch64-linux-gnu", f"--target={machine}-linux-gnu")
    # Muon's generated reverse-loop fix is necessary on wasm32 only. Disable
    # the patch generator in this separate stage *before* native configuration.
    native = native.replace("COPY native/CMakeLists.txt engine/", """COPY --from=recipe CMakeLists.txt engine/
RUN --network=none printf 'set(ORCA_LIBSLIC3R_PATCHED)\\n' > engine/cmake/OrcaSourcePatches.cmake""")
    return native + (HERE / "reference.Dockerfile").read_text().replace("@ELF@", elf)


def stage(kind, platform, root):
    for path, pin in PATCHES.items():
        verified(path, pin)
    verified(BRIDGE / "project.hpp", "e17735664fb4f8694330eea2cf712f57a6c2f333aaf64c0b580442641e600309")
    source = amd64.stage(provenance.ENGINE / "Dockerfile", platform)
    # Stop before the frozen smoke driver, its output pins and all subsequent
    # experiments. Reuse the exact archive checks, dependency and shim setup.
    deps, rest = source.split("FROM deps AS configured\n", 1)
    config = rest[:rest.index("FROM configured AS core")]
    if kind == "native":
        # Keep build-support setup, but do not even generate the wasm32
        # replacement in a native build. Native configures in its own prefix.
        config = config[:config.index(" && \\\n    emcmake cmake")] + "\n"
    stages = """FROM deps AS configured
COPY --from=adapter kernel.py ./
RUN --network=none python3 -B kernel.py source
""" + config + (HERE / "inputs.Dockerfile").read_text()
    if kind == "wasm":
        stages += (HERE / "Dockerfile.append").read_text()
    elif kind == "native":
        stages += native_stages(source, platform, root)
    else:
        raise ValueError("expected wasm or native")
    # Every configure, compile, link and bridge patch sees a read-only mount
    # of the archive, including deps_src. No writable overlay or copied core.
    recipe = deps + stages.replace("RUN --network=none ", f"RUN --network=none {MOUNT} ")
    (root / "Dockerfile").write_text(recipe)
    print(f"{gate.sha(recipe.encode())}  {platform} {kind} staged Dockerfile", file=sys.stderr)


def identities(text, names):
    rows = [line.split("  ", 1) for line in text.splitlines()]
    if tuple(name for _, name in rows) != names:
        raise ValueError("incomplete or unordered build identities")
    for digest, _ in rows:
        gate.check_digest(digest)
    return {name: digest for digest, name in rows}


if __name__ == "__main__":
    kind, platform, directory = sys.argv[1:]
    stage(kind, platform, Path(directory))
