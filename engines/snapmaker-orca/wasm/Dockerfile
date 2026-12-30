# Appended to factory/Dockerfile. Use the same verified tree and headers,
# never the Linux objects, system libraries or GUI.
FROM emscripten/emsdk@sha256:ee03ae8611b1f71584b8419bb0edcecbde7c1003a6d45269049bbb51df1227bd AS mesh
WORKDIR /mesh
ENV EMCC_CORES=1 BINARYEN_CORES=1
COPY --from=vendor /usr/include/boost include/boost/
COPY --from=vendor /usr/include/eigen3/Eigen include/Eigen/
COPY --from=vendor /usr/include/cereal include/cereal/
COPY --from=vendor /vendor/src src/
COPY --from=vendor /vendor/deps_src deps/
COPY wasm/serial.hpp .
RUN --network=none mkdir -p include/oneapi include/tbb && ln -s ../tbb include/oneapi/tbb && \
    for header in scalable_allocator parallel_for; do ln -s /mesh/serial.hpp include/tbb/$header.h; done && \
    printf '%s\n' '#include <mutex>' 'namespace boost { using std::lock_guard; }' > include/boost/thread/lock_guard.hpp && \
    printf '%s\n' '#include <mutex>' > include/boost/thread/mutex.hpp && \
    printf '%s\n' '#include <iostream>' '#define BOOST_LOG_TRIVIAL(level) std::cerr << #level ": "' > include/boost/log/trivial.hpp && \
    sed -i '/^#include <openssl\/evp.h>$/d' src/libslic3r/Utils.hpp && \
    echo '-std=c++17 -O2 -DNDEBUG -fwasm-exceptions -fsigned-char -ffp-contract=off -Isrc -Isrc/libslic3r -Iinclude -Ideps' > flags
# Edge indexing without pulling in CutUtils -> Model -> STEP/OCCT.
RUN --network=none echo '3171d9837f462fd8de09be7d36ece786093e066ea7f232b9839fb0420cf8f709  src/libslic3r/TriangleMesh.cpp' | sha256sum -c - && \
    printf '%s\n' '#include "TriangleMesh.hpp"' 'namespace Slic3r {' > edges.cpp && \
    sed -n '521,629p' src/libslic3r/TriangleMesh.cpp >> edges.cpp && echo '}' >> edges.cpp && \
    em++ @flags -c edges.cpp
RUN --network=none em++ @flags -c src/libslic3r/TriangleMeshSlicer.cpp
RUN --network=none em++ @flags -c src/libslic3r/Polygon.cpp src/libslic3r/MultiPoint.cpp
RUN --network=none em++ @flags -c src/libslic3r/clipper.cpp src/libslic3r/libslic3r.cpp
COPY wasm/mesh.cpp .
RUN --network=none em++ @flags mesh.cpp *.o --no-entry -sSTANDALONE_WASM -sFILESYSTEM=0 \
    -sALLOW_MEMORY_GROWTH=0 -sINITIAL_MEMORY=16777216 -sSTACK_SIZE=1048576 \
    -sMALLOC=emmalloc -sEXPORTED_FUNCTIONS=_input,_output,_slice -o mesh.wasm && \
    sha256sum mesh.wasm && wc -c mesh.wasm

FROM mcr.microsoft.com/playwright@sha256:6e51ecafc37cbc4a35e851b5610767561f89e7f0de7d2e91032b74a24f854199 AS browser
WORKDIR /test
COPY --from=mesh /mesh/mesh.wasm .
COPY wasm/mesh.sha256 .
RUN --network=none sha256sum -c mesh.sha256
COPY node_modules/playwright-core node_modules/playwright-core/
COPY wasm/browser.mjs wasm/worker.mjs wasm/plate.mjs ./
USER pwuser
ENV HOME=/tmp
