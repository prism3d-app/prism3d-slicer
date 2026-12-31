"""Build the pair/nine driver without running it or its predecessor drivers."""

import sys
from pathlib import Path

from engines.orca.inputs import verified
from qualification.comparisons import gate, provenance

from . import amd64, capacity

HERE = Path("engines/orca-adapter")
WIPE = "d8d49e7009bd8af6065e8b01f1d49a868cf7b8cf25df80acd9c6aa469bd776b6"
REFERENCE = "532c0599ce36784034c27485afd602b7d4721f42fc38325d27f4c22484093b3d"
CMAKE = "ba2e0b8f5dd4871017ce1a3e3d880d1b937c79093109012d9b539ba75b477b82"
TARGETS = {
    "linux/arm64": ("aarch64", amd64.ARM64, "AArch64"),
    "linux/amd64": ("x86_64", amd64.AMD64, "Advanced Micro Devices X86-64"),
}
DRIVER = "native-build/reference"
FILES = (
    "native/dependencies.patch", "initialize.patch", "trace.patch", "fillet.patch",
    "metadata.patch", "reference.patch", "engine/bridge/project.hpp",
    "engine/CMakeLists.txt", "engine/reference.cpp", "engine/bridge/cli_config.cpp",
    "native-build/build.ninja", "/resources/catalog.json", DRIVER,
)


def core(platform, machine):
    # Only the dependency, smoke (source preparation) and native build
    # stages. Exclude the proof, the ARM executable lock and every launch.
    source = amd64.stage(provenance.ENGINE / "Dockerfile", platform)
    smoke = source[:source.index("# Link the same compiled bridge")]
    native = source[source.index("FROM smoke AS native-deps"):source.index("COPY native/reference.sha256")]
    native = native.replace("--target=aarch64-linux-gnu", f"--target={machine}-linux-gnu")
    native = native.replace("COPY native/CMakeLists.txt", "COPY --from=recipe CMakeLists.txt")
    return smoke + native + """RUN --network=none echo 'include(reference.cmake)' >> engine/CMakeLists.txt && \\
    cmake --build native-build --target reference -j5 && ln -s /work/resources /resources
"""


def driver():
    # In the pinned wipe stages, the USER boundary separates compilation
    # from the ARM64-only executable checks and fixture runs.
    wipe = verified(provenance.CLI / "wipe/Dockerfile.append", WIPE).decode()
    steps = []
    for start in ("FROM native AS separate", "FROM separate AS contracted"):
        begin = wipe.index(start)
        steps.append(wipe[begin:wipe.index("USER 10001", begin)])
    plate = verified(HERE / "reference.Dockerfile", REFERENCE).decode()
    steps.append(plate[:plate.index("COPY --from=meshes")])
    return "\n".join(steps)


def stage(platform, root):
    machine, image, elf = TARGETS[platform]
    cmake = verified(provenance.ENGINE / "native/CMakeLists.txt", CMAKE).decode()
    if platform == "linux/amd64":
        cmake = cmake.replace('"aarch64"', '"x86_64"').replace("Linux arm64", "Linux amd64")
    (root / "CMakeLists.txt").write_text(cmake)
    dockerfile = root / "Dockerfile"
    dockerfile.write_text(core(platform, machine) + driver() + f"""
RUN --network=none LC_ALL=C readelf -h {DRIVER} > /header && \\
    grep -Eq '^  Class: +ELF64$' /header && \\
    grep -Eq '^  Machine: +{elf}$' /header && \\
    sha256sum {' '.join(FILES)} > /identity.sha256

FROM scratch AS plate-identity
COPY --from=plate-native /identity.sha256 /
""")
    print(f"Orca {provenance.UPSTREAM} pair/nine build only: {platform} {machine}-linux-gnu", file=sys.stderr)
    print(f"emscripten/emsdk@sha256:{image}", file=sys.stderr)
    print(f"{gate.sha(dockerfile.read_bytes())}  staged Dockerfile", file=sys.stderr)


def identities(path):
    pins = provenance.pins(path)
    if tuple(pins) != FILES or len(path.read_text().splitlines()) != len(FILES):
        raise ValueError("incomplete or duplicate reference identities")
    for digest in pins.values():
        gate.check_digest(digest)
    return pins


def report(platform, path):
    # A partial build or a stale control is not an identity proposal.
    pins = identities(path)
    for name, digest in pins.items():
        print(f"{digest}  {name}", file=sys.stderr)
    if platform == "linux/arm64":
        if pins[DRIVER] != capacity.NATIVE:
            raise ValueError("changed ARM64 pair/nine reference")
        print("Verified ARM64 reference (build only)", file=sys.stderr)
    elif platform == "linux/amd64":
        if pins[DRIVER] == capacity.NATIVE:
            raise ValueError("AMD64 reused the ARM64 reference")
        print("Proposed AMD64 reference (build only, not a lock)", file=sys.stderr)
    else:
        raise ValueError("unknown reference platform")
    print(f"{pins[DRIVER]}  {DRIVER}")


if __name__ == "__main__":
    action, platform, path = sys.argv[1:]
    {"stage": stage, "report": report}[action](platform, Path(path))
