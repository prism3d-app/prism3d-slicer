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
    for header in blocked_range concurrent_vector parallel_for parallel_reduce scalable_allocator spin_mutex task_arena; do \
        ln -s /cross/serial.hpp "include/tbb/$header.h"; done && \
    echo 'namespace boost { using std::lock_guard; }' > include/boost/thread/lock_guard.hpp && \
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

FROM cross AS module
COPY --from=configured /usr/local/include/nanosvg include/nanosvg/
RUN --network=none em++ @flags -c src/libslic3r/GCode/GCodeProcessor.cpp
COPY families/slic3r/*.hpp families/slic3r/
COPY wasm/*.hpp wasm/module.cpp wasm/deny.cpp ./
RUN --network=none em++ @flags module.cpp deny.cpp *.o --no-entry -sSTANDALONE_WASM -sFILESYSTEM=0 \
    -Wl,--wrap=__wasi_fd_write,--wrap=__wasi_fd_seek,--wrap=__wasi_fd_close \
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
