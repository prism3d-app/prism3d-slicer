
# Extend the checked 700-layer worker only. Keep this header rebuild cached
# separately from the measurement and bridge changes below.
FROM long-worker AS checked-full
COPY --from=long full.sha256 build/
RUN --network=none cd build && sha256sum --check full.sha256

FROM checked-full AS segmented
COPY --from=memory segments.patch ./
RUN --network=none python3 -B - <<'PY'
from pathlib import Path
from inputs import PATCHES, apply

PATCHES["segments.patch"] = (
    "limits.patch",
    "b45f5a05e7323fbaac5d10904878a4a05904a64c64b3bb709d74b7a965fd7f83",
    {
        "orca/src/libslic3r/GCode/GCodeProcessor.hpp": "7e6c3c16b62f4e70e19d1de0aebd4b6c273feeecc4dc3a390cc47db6f27c382d",
        "engine/bridge/toolpaths.cpp": "905f953090f305a03752d1a0c9d108b3f1c5feaf93a96b02a3a7d74df9085c34",
    },
)
apply(Path.cwd(), "segments.patch")
PY
RUN --network=none cmake --build build --target browser -j1

FROM segmented AS compact-worker
COPY --from=memory capture.patch ./
RUN --network=none python3 -B - <<'PY'
from pathlib import Path
from inputs import PATCHES, apply

PATCHES["capture.patch"] = (
    "segments.patch",
    "2d91a3cde6baec1d6a7ada125482ad60d4e1d94c8cb80b81e581a9fc7f73fc9c",
    {
        "orca/src/libslic3r/GCode/GCodeProcessor.cpp": "2489e60ab6daf45abb1bb99ac252621ccd1f50cfa63e8645dd1974bfc2670704",
        "engine/bounded_output.hpp": "87bddcf7c94ff8cab74f24372daf4502baf0b09f7af942b3752e3a19f36fa554",
        "engine/browser.cpp": "c2012d095275d1e8079754e248934043b0affe1fc2a701890056098f4e4d09f7",
        "engine/probe.cpp": "892e2f50c98e95390b112dad51b60ae28f55868dc83c5a64a2032c4234686993",
    },
)
apply(Path.cwd(), "capture.patch")
PY
RUN --network=none echo 'target_link_options(browser PRIVATE -sMAXIMUM_MEMORY=2560MB)' >> engine/CMakeLists.txt && \
    cmake --build build --target browser -j1

FROM scratch AS compact
COPY --from=compact-worker /work/build/browser.mjs /work/build/browser.wasm /

FROM checked-full AS traced-worker
COPY --from=memory trace.patch ./
RUN --network=none python3 -B - <<'PY'
from pathlib import Path
from inputs import PATCHES, apply

PATCHES["trace.patch"] = (
    "limits.patch",
    "7c6e6f5ced863fd74b492c30cdb828e68e397b22717259f94c0f7609922b5e5f",
    {"orca/src/libslic3r/GCode/GCodeProcessor.cpp": "ed41224b493bff445f110f184384593d7940d48d66960908509c900bdae0545c"},
)
apply(Path.cwd(), "trace.patch")
PY
RUN --network=none cmake --build build --target browser -j1

FROM scratch AS trace
COPY --from=traced-worker /work/build/browser.mjs /work/build/browser.wasm /
