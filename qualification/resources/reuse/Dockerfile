
# Extend only the checked phase experiment. Use the two #20 fill controls
# identically in both arms so we can compare whole exports to Linux.
FROM metered AS aligned
COPY --from=phases timed.sha256 build/
RUN --network=none cd build && sha256sum --check timed.sha256
COPY --from=region region.patch ./
COPY --from=region region_index.hpp orca/src/libslic3r/Fill/
COPY --from=hatch ties.patch ./
COPY --from=hatch arc_order.hpp orca/src/libslic3r/Fill/
RUN --network=none python3 -B - <<'PY'
from pathlib import Path

from inputs import PATCHES, apply

PATCHES["region.patch"] = (
    "meter.patch",
    "1c336d7ab1228cb92fd13e0789e03c563543b6a8245d38f64d02aefa500140a3",
    {"orca/src/libslic3r/Fill/region_index.hpp": "34743f77a5346196513598779d56119523c3c52c200e59bfacae04a668c6d152"},
)
PATCHES["ties.patch"] = (
    "region.patch",
    "79c3ea04d5f8f86f06fa6fbe2222b28101b085b7157b6e1594bd4bd2438a5832",
    {"orca/src/libslic3r/Fill/arc_order.hpp": "771a48ff30246b65cbb027306b7179b835fff2b22bb8ff8908a9af6b123dafc9"},
)
apply(Path.cwd(), "region.patch")
apply(Path.cwd(), "ties.patch")
PY
RUN --network=none cmake --build build --target libslic3r -j1

FROM aligned AS memoized
COPY --from=experiment diagram.hpp orca/src/libslic3r/Arachne/
COPY --from=experiment reuse.patch ./
RUN --network=none python3 -B - <<'PY'
from pathlib import Path

from inputs import PATCHES, apply

PATCHES["reuse.patch"] = (
    "ties.patch",
    "5bd3ce1c4531335a1a50477db322a2d4ba420cbbf74327991b8116a6b6ed9ff2",
    {"orca/src/libslic3r/Arachne/diagram.hpp": "8bddcc071f859da3c3270d31fb71361b64e5ca77d7d33ab840828a42ff9075e7"},
)
apply(Path.cwd(), "reuse.patch")
PY
RUN --network=none cmake --build build --target browser -j1

FROM scratch AS reuse
COPY --from=memoized /work/build/browser.mjs /work/build/browser.wasm /

# The original ELF has already produced both boxes. Change only its fixed
# fixture selection, not native libslic3r, settings or the export path.
FROM native AS knurl-reference
USER root
COPY --from=experiment native.patch ./
RUN --network=none python3 -B - <<'PY'
from pathlib import Path

from inputs import PATCHES, apply

PATCHES["native.patch"] = (
    "native/dependencies.patch",
    "f651205f83bc1355bcd0958eeeda5feb6a68a241b0fa5390da40b0e89f6692d0",
    {"engine/reference.cpp": "7a4dd4447e6c0ae4b30bda959cec396a0a5d49c57c2ff13f872cbea3037d7a55"},
)
apply(Path.cwd(), "native.patch")
PY
RUN --network=none cmake --build native-build --target reference -j1 && \
    echo "5080e9c543e92c31a5723a8f73cbc4798bd1ef1c2712da0468f10092d2a2669c  native-build/reference" | sha256sum -c -
COPY --from=meshes *.stl /fixtures/
USER 10001
RUN --network=none --mount=type=tmpfs,target=/tmp,size=268435456 \
    timeout 60 native-build/reference short && timeout 60 native-build/reference pair && \
    timeout 60 native-build/reference taper

FROM scratch AS oracle
COPY --from=knurl-reference /evidence/ /
