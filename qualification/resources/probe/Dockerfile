# Append to the pinned experiment recipe. Start only after the stock
# worker's own digest checks. No change to any frozen build target.
FROM worker AS export-probe
COPY --from=probe postprocess.patch ./
RUN --network=none python3 -B - <<'PY'
from pathlib import Path
from inputs import PATCHES, apply
PATCHES["postprocess.patch"] = (
    "u1.patch",
    "008253b6185bd29fa673f88a5250aaa05363d8da5b94fe1852f987ccba2a07e5",
    {},
)
apply(Path.cwd(), "postprocess.patch")
PY
RUN --network=none cmake --build build --target libslic3r -j2
COPY --from=family bounded_output.hpp engine/
COPY --from=probe probe.cpp engine/
RUN --network=none echo 'target_sources(browser PRIVATE probe.cpp)' >> engine/CMakeLists.txt && \
    echo 'target_link_options(browser PRIVATE -sEXPORTED_RUNTIME_METHODS=HEAPU8,FS,UTF8ToString)' >> engine/CMakeLists.txt && \
    cmake --build build --target browser -j2

FROM scratch AS diagnostic
COPY --from=export-probe /work/build/browser.mjs /work/build/browser.wasm /
