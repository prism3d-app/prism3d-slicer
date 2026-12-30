
# Rebuild only the Arachne translation unit and relink the compact history
# worker. The native oracle never sees this patch.
FROM measured-history AS paths-worker
COPY --from=records history.sha256 build/
RUN --network=none cd build && sha256sum --check history.sha256
COPY --from=junctions junction_view.hpp orca/src/libslic3r/Arachne/
COPY --from=junctions paths.patch ./
RUN --network=none python3 -B - <<'PY'
from pathlib import Path
from inputs import PATCHES, apply

PATCHES["paths.patch"] = (
    "timings.patch",
    "65593a8162343d5329aa23cd24d6b72f2299b1c4da8676eb3b3892b51f3cd077",
    {
        "orca/src/libslic3r/Arachne/SkeletalTrapezoidation.cpp": "d06f351df2ef11aa4d46e73aba65c95f82388f92b61516ce90a03c618915ec33",
        "orca/src/libslic3r/Arachne/junction_view.hpp": "19d6ae53a283331e246446e5997fbe93c95c58251e2d24c327925e705f367c26",
    },
)
apply(Path.cwd(), "paths.patch")
PY
RUN --network=none cmake --build build --target browser -j1

FROM scratch AS paths
COPY --from=paths-worker /work/build/browser.mjs /work/build/browser.wasm /
