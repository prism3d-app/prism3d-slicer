
# A link flag cannot turn the serial core into a threaded build. Check
# the pinned port's configure refusal, without fetching or running MT code.
FROM memoized AS serial-check
COPY --from=experiment reuse.sha256 build/
RUN --network=none cd build && sha256sum --check reuse.sha256
RUN --network=none test ! -d prefix-mt && \
    if emcmake cmake -G Ninja -C prefix-st/share/orcawasm/initial-cache.cmake \
        -S engine -B mt-check -DORCA_SRC=/work/orca -DENGINE_VARIANT=mt >mt.log 2>&1; \
    then exit 1; else grep -F 'ENGINE_VARIANT=mt but the initial cache is for the' mt.log; fi
# Feature check only: leave dependencies unresolved. Neither fragment
# runs or leaves tmpfs. The actual worker still links only serial objects.
RUN --network=none --mount=type=tmpfs,target=/tmp,size=134217728 \
    em++ -std=c++17 -pthread -c engine/probe.cpp -o /tmp/mt-probe.o && \
    linker=/emsdk/upstream/bin/wasm-ld && \
    "$linker" --shared-memory --allow-undefined --no-entry /tmp/mt-probe.o -o /tmp/mt.wasm && \
    if "$linker" --shared-memory --allow-undefined --no-entry build/CMakeFiles/browser.dir/probe.cpp.o \
        -o /tmp/st.wasm 2>/tmp/st.log; \
    then exit 1; else grep -F -- '--shared-memory is disallowed by build/CMakeFiles/browser.dir/probe.cpp.o' /tmp/st.log; fi

FROM serial-check AS long-worker
COPY --from=long limits.patch ./
RUN --network=none python3 -B - <<'PY'
from pathlib import Path

from inputs import PATCHES, apply

PATCHES["limits.patch"] = (
    "reuse.patch",
    "b46e9037da5c73b8cd918767d6d1ff20faf62e7ce056c3c0d01739d1387c609a",
    {
        "engine/browser.cpp": "8bd450d139731a39668fb69907ae3b602a7234be13deaec26421984a7a570722",
        "engine/probe.cpp": "1c801440c4e8cbd9b22a902b22a03b933e4db4e375241d73434ced8f2ff7386e",
    },
)
apply(Path.cwd(), "limits.patch")
PY
RUN --network=none echo 'target_link_options(browser PRIVATE -sMAXIMUM_MEMORY=4096MB)' >> engine/CMakeLists.txt && \
    cmake --build build --target browser -j1 && sha256sum build/browser.*

FROM scratch AS full
COPY --from=long-worker /work/build/browser.mjs /work/build/browser.wasm /

FROM knurl-reference AS long-native
USER root
COPY --from=long native.patch full-native.patch
RUN --network=none python3 -B - <<'PY'
from pathlib import Path

from inputs import PATCHES, apply

PATCHES["full-native.patch"] = (
    "native.patch",
    "be75317aecc4202ee25c763290f439298fd57f8ccca17be897693fed65c2d2c1",
    {},
)
apply(Path.cwd(), "full-native.patch")
PY
RUN --network=none cmake --build native-build --target reference -j1 && \
    echo "e0ec59af1332a2a8ed0fe5bfacdc6d11bc3bbd24cf655638cf9f5b4db231d25f  native-build/reference" | sha256sum -c -
USER 10001
RUN --network=none --mount=type=tmpfs,target=/tmp,size=268435456 \
    timeout -k 5s 8m native-build/reference nine

FROM scratch AS long-oracle
COPY --from=long-native /evidence/ /
