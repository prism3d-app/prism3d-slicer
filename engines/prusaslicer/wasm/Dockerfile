# Appended to the native recipe by verify.sh. Use its verified sources,
# generated headers and Debian header dependencies, never ARM64 objects.
FROM emscripten/emsdk@sha256:ee03ae8611b1f71584b8419bb0edcecbde7c1003a6d45269049bbb51df1227bd AS cross
ENV EMCC_CORES=1 BINARYEN_CORES=1
WORKDIR /cross
COPY --from=configured /usr/include/boost include/boost/
COPY --from=configured /usr/include/cereal include/cereal/
COPY --from=configured /usr/include/eigen3/Eigen include/Eigen/
COPY --from=configured /usr/include/libqhullcpp include/libqhullcpp/
COPY --from=configured /usr/include/libqhull_r include/libqhull_r/
COPY --from=configured /build/src/libslic3r/libslic3r_version.h include/
COPY --from=configured /src/src/libslic3r src/libslic3r/
COPY --from=configured /src/src/clipper src/clipper/
COPY --from=configured /src/bundled_deps deps/
COPY --from=configured /src/libbgcode-*/src/LibBGCode bg/
COPY --from=configured /usr/local/include/LibBGCode/ include/LibBGCode/
COPY --from=configured /src/heatshrink-0.4.1 heatshrink/
COPY zlib.zip .
RUN --network=none echo '72af66d44fcc14c22013b46b814d5d2514673dda3d115e64b690c1ad636e7b17  zlib.zip' | sha256sum -c - && \
    unzip -q zlib.zip && \
    emcc -O2 -c heatshrink/heatshrink_encoder.c heatshrink/heatshrink_decoder.c && \
    cd zlib-1.3.1 && emcc -O2 -c adler32.c crc32.c deflate.c inflate.c inftrees.c inffast.c \
        trees.c zutil.c compress.c uncompr.c && mv *.o ..
RUN --network=none echo '-std=c++17 -O2 -DNDEBUG -fwasm-exceptions -I. -Isrc -Iinclude -Iinclude/LibBGCode -Ibg -Izlib-1.3.1 -Ideps/admesh -Ideps/ankerl -Ideps/localesutils -Ideps/semver -Ideps/int128 -Ideps/tcbspan -Ideps/fast_float' > flags && \
    em++ @flags -DLibBGCode_VERSION='"0.3.0"' -c bg/core/core.cpp bg/binarize/*.cpp bg/convert/convert.cpp
COPY wasm/serial.hpp .
RUN --network=none mkdir -p include/tbb include/oneapi && ln -s ../tbb include/oneapi/tbb && \
    for header in blocked_range concurrent_vector parallel_for parallel_reduce partitioner \
        scalable_allocator spin_mutex task_arena task_group; do \
        ln -s /cross/serial.hpp "include/tbb/$header.h"; done && \
    printf '%s\n' '#include <mutex>' 'namespace boost { using std::lock_guard; }' > include/boost/thread/lock_guard.hpp && \
    echo '#define BOOST_LOG_TRIVIAL(level) for (; false;) std::cerr' > include/boost/log/trivial.hpp
RUN --network=none em++ @flags -c src/libslic3r/TriangleMeshSlicer.cpp
RUN --network=none em++ @flags -c src/libslic3r/TriangleMesh.cpp
RUN --network=none em++ @flags -c src/libslic3r/clipper.cpp src/libslic3r/ClipperUtils.cpp
RUN --network=none em++ @flags -c src/libslic3r/ExPolygon.cpp src/libslic3r/Polygon.cpp \
    src/libslic3r/MultiPoint.cpp src/libslic3r/Point.cpp src/libslic3r/Polyline.cpp src/libslic3r/Line.cpp

FROM adapter AS comparator
COPY wasm/layers.hpp wasm/reference.cpp /port/
RUN --network=none printf '%s\n' \
        'add_executable(reference /port/reference.cpp)' \
        'target_link_libraries(reference PRIVATE libslic3r TBB::tbb)' \
        'target_link_options(reference PRIVATE -Wl,--gc-sections)' >> CMakeLists.txt && \
    cmake --build /build -j1 --target reference && sha256sum /build/reference

FROM native AS fixtures
COPY --from=comparator /build/reference /reference
COPY wasm/reference.sha256 /
CMD ["sh", "-ec", "sha256sum -c candidate.sha256 reference.sha256 >&2; sha256sum --quiet -c build.sha256 >&2; timeout 360 /prusa-check >&2; cd /tmp; timeout 20 /reference >&2; sha256sum * >&2; tar cf - *"]

FROM cross AS schedule
COPY --from=configured /usr/local/include/nanosvg include/nanosvg/
COPY --from=configured /src/src/libseqarrange/include/ include/
COPY wasm/scheduler.hpp src/libslic3r/Thread.hpp
COPY wasm/pipeline.hpp include/tbb/parallel_pipeline.h
# Select the ordered oneAPI interface in GCode.cpp. Boost.Beast's
# thumbnail header transitively includes Asio; no thread or signal API.
RUN --network=none echo '#define TBB_VERSION_MAJOR 2021' > include/tbb/version.h && \
    echo '-Ideps/libigl -Ideps/agg -DBOOST_ASIO_DISABLE_THREADS' >> flags
# Compile the real scheduler and its callers. Keep these unlinked objects
# separate: unresolved dependencies must never become imports or stubs.
RUN --network=none mkdir print && \
    for unit in Print PrintApply PrintBase PrintObject PrintObjectSlice PrintConfig Config Model \
        PerimeterGenerator Fill/Fill SupportSpotsGenerator Support/SupportMaterial \
        Support/TreeModelVolumes Support/TreeSupport Support/OrganicSupport \
        Brim ArrangeHelper GCode/ConflictChecker GCode; do \
        em++ @flags -O0 -c "src/libslic3r/$unit.cpp" -o "print/${unit##*/}.o" || exit 1; done

FROM schedule AS module
RUN --network=none em++ @flags -c src/libslic3r/GCode/GCodeProcessor.cpp
# Only defer the eager bridge-flow cache warmup (which instantiates
# every pattern). Leave Fill::use_bridge_flow and its lazy lookup intact.
RUN --network=none echo 'bed5d505c1f6c841951d515dc0d8e6ed05a59d68ee0ae733bd2c6f495e5695af  src/libslic3r/Fill/FillBase.cpp' | sha256sum -c - && \
    sed -i '/^static bool use_bridge_flow_initializer = Fill::use_bridge_flow(ipGrid);$/d' src/libslic3r/Fill/FillBase.cpp && \
    em++ @flags -c src/libslic3r/BoundingBox.cpp src/libslic3r/Fill/FillBase.cpp src/libslic3r/Fill/FillRectilinear.cpp
COPY families/slic3r/*.hpp families/slic3r/
COPY wasm/layers.hpp wasm/mesh.hpp wasm/infill.hpp wasm/codec.hpp wasm/module.cpp wasm/deny.cpp ./
RUN --network=none em++ @flags module.cpp deny.cpp *.o --no-entry -sSTANDALONE_WASM -sFILESYSTEM=0 \
    -Wl,--wrap=getenv,--wrap=__wasi_fd_write,--wrap=__wasi_fd_seek,--wrap=__wasi_fd_close \
    -sALLOW_MEMORY_GROWTH=0 -sINITIAL_MEMORY=16777216 -sSTACK_SIZE=1048576 \
    -sABORTING_MALLOC=0 -sMALLOC=emmalloc -sEXPORTED_FUNCTIONS=_input,_output,_exercise \
    -o probe.wasm && sha256sum probe.wasm && wc -c probe.wasm && \
    node -e 'require("assert").deepStrictEqual(WebAssembly.Module.imports(new WebAssembly.Module(require("fs").readFileSync("probe.wasm"))), [])'

FROM mcr.microsoft.com/playwright@sha256:6e51ecafc37cbc4a35e851b5610767561f89e7f0de7d2e91032b74a24f854199 AS browser
WORKDIR /test
COPY --from=module /cross/probe.wasm .
COPY wasm/module.sha256 .
RUN --network=none sha256sum -c module.sha256
COPY node_modules/ node_modules/
COPY wasm/browser.mjs wasm/worker.mjs ./
USER pwuser
ENV HOME=/tmp
CMD ["sh", "-ec", "mkdir /tmp/data; tar xf - --no-same-owner -C /tmp/data; timeout 120 node browser.mjs"]
