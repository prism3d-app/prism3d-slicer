
# Keep the checked export path. Change only the worker's retained move
# records, rebuilding all consumers of the changed header together.
FROM compact-worker AS checked-compact
COPY --from=memory compact.sha256 build/
RUN --network=none cd build && sha256sum --check compact.sha256

FROM checked-compact AS history-worker
COPY --from=records history.patch ./
RUN --network=none python3 -B - <<'PY'
from pathlib import Path
from inputs import PATCHES, apply

PATCHES["history.patch"] = (
    "capture.patch",
    "737ce39784d463c5c0b66941faf914d50cc57485275d203eda971a960f11509f",
    {
        "orca/src/libslic3r/GCode/GCodeProcessor.hpp": "c4148dc415e2b2d7c7b0c64655fa8f8e501a59130c48693c9602c65ea25e16ae",
        "orca/src/libslic3r/GCode/GCodeProcessor.cpp": "a6de78477d3eaf63c28b16c876e1df45ecf8d01169d117b8853fcc45928dc30b",
    },
)
apply(Path.cwd(), "history.patch")
PY
RUN --network=none echo 'target_link_options(browser PRIVATE -sMAXIMUM_MEMORY=2047MB)' >> engine/CMakeLists.txt && \
    cmake --build build --target browser -j1

# Observe the same fields in both layouts, before postprocessing. Only
# GCodeProcessor.cpp and the final link change in these incremental steps.
FROM checked-compact AS timing-worker
COPY --from=records timings.patch ./
RUN --network=none python3 -B - <<'PY'
from pathlib import Path
from inputs import PATCHES, apply

PATCHES["timings.patch"] = (
    "capture.patch",
    "25ad02b0d2a950937554efcec65fd28c7d357c7073314d98adb1c67f0befd8d1",
    {"orca/src/libslic3r/GCode/GCodeProcessor.cpp": "a6de78477d3eaf63c28b16c876e1df45ecf8d01169d117b8853fcc45928dc30b"},
)
apply(Path.cwd(), "timings.patch")
PY
RUN --network=none cmake --build build --target browser -j1

FROM scratch AS history-control
COPY --from=timing-worker /work/build/browser.mjs /work/build/browser.wasm /

FROM history-worker AS measured-history
COPY --from=records timings.patch ./
RUN --network=none python3 -B - <<'PY'
from pathlib import Path
from inputs import PATCHES, apply

PATCHES["timings.patch"] = (
    "history.patch",
    "25ad02b0d2a950937554efcec65fd28c7d357c7073314d98adb1c67f0befd8d1",
    {"orca/src/libslic3r/GCode/GCodeProcessor.cpp": "23c07f218b55b3e6a6ac4affe2a53af971a64aeb9c7c8b532a58f2b4dd1d7786"},
)
apply(Path.cwd(), "timings.patch")
PY
RUN --network=none cmake --build build --target browser -j1

FROM scratch AS history
COPY --from=measured-history /work/build/browser.mjs /work/build/browser.wasm /
