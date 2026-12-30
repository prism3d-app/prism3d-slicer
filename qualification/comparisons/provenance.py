"""Collect the identities used by the existing U1 runners. Paths are repository-local."""

import json
from pathlib import Path

from .gate import Build, sha

ENGINE = Path("engines/orca")
TOOLS = Path("tools/ci")
CLI = TOOLS / "orca_cli"
TRIAL = TOOLS / "compare_orca_u1_candidate"
HATCH = TOOLS / "compare_orca_u1_crosshatch"
TRACE = TOOLS / "compare_orca_u1_trace"
DRIVER = "Chromium 161.0.8219.4"
UPSTREAM = "3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a"
APP = "e3ac339c77614f7a19626884f79b6149a4c77f83"
PROFILES = "72d78615b30645f044c7e2beb6cad23de9879f9fa512fa110f2586b348ca9a20"
RELEASE_ELF = "f75199256a7be00bd3c318b6fac80d44294090ea818058b5378b1f46c183a74d"
CONTRACTED = {
    "native": "43726fa1772c93e73b933c6e8dd873ad484a92587d566adf3b3e5135b75e6d1f",
    "channel": "f617c484697cd89e2b3342bd073e196ddd2f56e7ea5b7ff7b495f1c80b891425",
}


def pins(path: Path) -> dict[str, str]:
    return {
        name: digest
        for digest, name in (
            line.split("  ", 1) for line in path.read_text().splitlines() if line
        )
    }


def files(*paths: Path) -> dict[str, str]:
    return {str(path): sha(path.read_bytes()) for path in paths}


def recipe() -> dict:
    if sha((ENGINE / "u1.sha256").read_bytes()) != PROFILES:
        raise ValueError("changed U1 preset chain")
    core = files(ENGINE / "deps.patch", ENGINE / "core.patch", ENGINE / "u1.patch")
    return {
        "upstream": UPSTREAM,
        "appLauncher": APP,
        "releaseElf": RELEASE_ELF,
        "profiles": pins(ENGINE / "u1.sha256"),
        "basePatches": core,
        "nativePatches": files(ENGINE / "native/dependencies.patch"),
        "finePatch": files(ENGINE / "fine.patch"),
        "geometryPatches": files(CLI / "channel/geometry.patch"),
        "channelNative": files(
            CLI / "channel/trace.patch",
            CLI / "channel/matrix.sh",
            CLI / "channel/native.sha256",
        ),
        "contractedPatches": files(
            CLI / "candidate/initialize.patch",
            CLI / "wipe/trace.patch",
            TRIAL / "channel.patch",
        ),
        "fusedPatches": files(
            TRIAL / "region.patch",
            HATCH / "ties.patch",
            CLI / "candidate/initialize.patch",
            CLI / "candidate/observe.patch",
            CLI / "wipe/fused.patch",
        ),
        "inputs": files(
            ENGINE / "Dockerfile",
            ENGINE / "inputs.py",
            ENGINE / "profiles.py",
            ENGINE / "browser.cpp",
            ENGINE / "browser.cmake",
            ENGINE / "smoke.cpp",
            ENGINE / "smoke.cmake",
            *sorted((ENGINE / "tbb").glob("*.h")),
            ENGINE / "native/CMakeLists.txt",
            ENGINE / "native/reference.cmake",
            ENGINE / "native/reference.cpp",
            CLI / "capture.rs",
            CLI / "run.sh",
            CLI / "candidate/build.sh",
            CLI / "candidate/project.hpp",
            CLI / "candidate/slice.mjs",
            TRACE / "browser.cjs",
            TRIAL / "region_index.hpp",
            HATCH / "arc_order.hpp",
            *(
                folder / "Dockerfile.append"
                for folder in (
                    CLI,
                    TRACE,
                    TRIAL,
                    HATCH,
                    CLI / "candidate",
                    CLI / "wipe",
                    CLI / "channel",
                )
            ),
        ),
        "toolchain": "emsdk 6.0.10 / Linux arm64 Clang 24",
        "browser": DRIVER,
        "driver": "playwright-core 1.66.1",
        "driverImage": "mcr.microsoft.com/playwright@sha256:6e51ecafc37cbc4a35e851b5610767561f89e7f0de7d2e91032b74a24f854199",
        "historicalResourceRunner": files(
            *(
                Path("qualification/resources") / name
                for name in (
                    "run.sh",
                    "replay.mjs",
                    "check.mjs",
                    "fixtures.mjs",
                    "trial.mjs",
                    "worker.mjs",
                )
            )
        ),
        "workerLocks": {
            "stock": pins(ENGINE / "browser.sha256"),
            "fine": pins(ENGINE / "browser-fine.sha256"),
            "fused": pins(CLI / "wipe/worker.sha256"),
            "geometry": pins(CLI / "channel/worker.sha256"),
        },
    }


def identity(manifest: dict) -> str:
    return sha(json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode())


def worker(root: Path, name: str, manifest: dict) -> Build:
    lock = manifest["workerLocks"][name]
    folder = root / "stock" if name == "stock" else root
    for path, digest in lock.items():
        if sha((folder / path).read_bytes()) != digest:
            raise ValueError(f"changed {name} worker: {path}")
    module = "browser.wasm" if name == "stock" else f"{name}/browser.wasm"
    return Build(
        f"{DRIVER} / arm64 / wasm32-serial / {name}", lock[module], identity(manifest)
    )


def native(root: Path, name: str, manifest: dict, frozen: bool) -> Build:
    which = "channel" if name in ("south", "west") else "native"
    folder = root / ("native" if frozen else "contracted")
    (pin,) = pins(folder / f"{which}.sha256").values()
    expected = (
        pins(ENGINE / "native/reference.sha256")["native-build/reference"]
        if frozen
        else CONTRACTED[which]
    )
    if pin != expected:
        raise ValueError("changed native build")
    return Build("linux-arm64 / native core", pin, identity(manifest))
