
# Append after probe/Dockerfile. Reuse its objects and verify its unmodified
# outputs before rebuilding only the instrumented units and relinking.
FROM export-probe AS metered
COPY --from=probe diagnostic.sha256 build/
RUN --network=none cd build && sha256sum --check diagnostic.sha256
COPY --from=phases meter.hpp orca/src/libslic3r/
COPY --from=phases meter.patch ./
RUN --network=none python3 -B - <<'PY'
from pathlib import Path
from inputs import PATCHES, apply
PATCHES["meter.patch"] = (
    "postprocess.patch",
    "7a1c7de915cbe184a23f6d55975d8c3b09984f9f0f9ca358bb5ca1a5a5e0d8fc",
    {"orca/src/libslic3r/meter.hpp": "8981fce7b8492b82fd338961a926bbdb089007ca65f059a1ee13bd3f8ee60e96"},
)
apply(Path.cwd(), "meter.patch")
PY
RUN --network=none cmake --build build --target browser -j1

FROM scratch AS timed
COPY --from=metered /work/build/browser.mjs /work/build/browser.wasm /
