"""Stage a native compiler for plate builds, never change the frozen proof."""

import sys
from pathlib import Path

from engines.orca.inputs import verified

BASE = "ceb8972477e96662012ec8293654131deb319b1ef4f283da2e38380ee4876d73"
# Platform leaves of the same emscripten/emsdk:6.0.10 index.
ARM64 = "ee03ae8611b1f71584b8419bb0edcecbde7c1003a6d45269049bbb51df1227bd"
AMD64 = "d4d9b9a07e28f8795ebca83b4b3bf98febb65f956e1364ac32483eea3d99bd8f"
IMAGES = {"linux/amd64": AMD64, "linux/arm64": ARM64}


def stage(path, platform):
    image = IMAGES[platform]
    source = verified(path, BASE).decode()
    deps = f"FROM emscripten/emsdk@sha256:{ARM64} AS deps\n"
    if source.count(deps) != 1:
        raise ValueError("unexpected frozen emsdk stage")
    # The selected buildx worker can differ from the local Docker daemon.
    return source.replace(
        deps,
        f"FROM emscripten/emsdk@sha256:{image} AS deps\n"
        "ARG BUILDPLATFORM\n"
        f'RUN --network=none test "$BUILDPLATFORM" = {platform}\n',
    )


if __name__ == "__main__":
    (platform,) = sys.argv[1:]
    sys.stdout.write(stage(Path("engines/orca/Dockerfile"), platform))
