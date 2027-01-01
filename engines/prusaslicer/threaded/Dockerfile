# syntax=docker/dockerfile:1@sha256:572cebbc2b15e6f84c077742952674889cb63cd5e9b80abdffcbe587b6f19183
ARG TARGETARCH
FROM emscripten/emsdk@sha256:ee03ae8611b1f71584b8419bb0edcecbde7c1003a6d45269049bbb51df1227bd AS sdk-arm64
FROM emscripten/emsdk@sha256:d4d9b9a07e28f8795ebca83b4b3bf98febb65f956e1364ac32483eea3d99bd8f AS sdk-amd64
FROM sdk-${TARGETARCH} AS build
ARG BUILDPLATFORM
ARG TARGETPLATFORM
ARG TARGETARCH
WORKDIR /work
RUN --network=none test "$BUILDPLATFORM" = "$TARGETPLATFORM" && \
    test "$(dpkg --print-architecture)" = "$TARGETARCH" && \
    test "$(em++ -dumpversion)" = 6.0.10
# Reproduce the failure in the actual PrusaSlicer v2.9.8 dependency. Never
# patch it into a different scheduler or silently promote the alternate pin.
ADD --checksum=sha256:83ea786c964a384dd72534f9854b419716f412f9d43c0be88d41874763e7bb47 \
    https://codeload.github.com/uxlfoundation/oneTBB/zip/refs/tags/v2021.5.0 /work/stock.zip
RUN --network=none unzip -q stock.zip && \
    emcmake cmake -S oneTBB-2021.5.0 -B stock -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_CXX_FLAGS="-pthread -fwasm-exceptions" -DTBB_TEST=OFF -DTBB_STRICT=OFF \
        -DTBB_DISABLE_HWLOC_AUTOMATIC_SEARCH=ON -DBUILD_SHARED_LIBS=OFF && \
    ! cmake --build stock -j2 --target tbb >/work/stock.log 2>&1 && \
    grep -Fq "unsupported option '-mrtm' for target 'wasm32-unknown-emscripten'" /work/stock.log && \
    grep -Fq "unsupported option '-mwaitpkg' for target 'wasm32-unknown-emscripten'" /work/stock.log
# Current upstream WebAssembly support. This is an experimental dependency
# candidate, not a replacement for PrusaSlicer's native dependency pin.
ADD --checksum=sha256:fc10ae1b4e53b79921b9c45994a4552d1bc5581c4827ccb19b6b6f88aac1998d \
    https://codeload.github.com/uxlfoundation/oneTBB/zip/ffcea93a2c43897055bc98b8df296ced0a5faa45 /work/tbb.zip
RUN --network=none unzip -q tbb.zip && mv oneTBB-ffcea93a2c43897055bc98b8df296ced0a5faa45 tbb
RUN --network=none emcmake cmake -S tbb -B out -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_CXX_FLAGS="-pthread -fwasm-exceptions" -DTBB_TEST=OFF -DTBB_STRICT=OFF \
        -DTBB_DISABLE_HWLOC_AUTOMATIC_SEARCH=ON -DBUILD_SHARED_LIBS=OFF && \
    cmake --build out -j4 --target tbb
COPY probe.cpp .
RUN --network=none set -- out/clang*_32_release/libtbb.a; test "$#" -eq 1 && test -f "$1" && \
    mkdir /probe && em++ -O2 -std=c++17 -pthread -fwasm-exceptions -I tbb/include probe.cpp \
        "$1" -sENVIRONMENT=web,worker -sMODULARIZE=1 -sEXPORT_ES6=1 \
        -sPROXY_TO_PTHREAD=1 -sPTHREAD_POOL_SIZE=3 -sEXIT_RUNTIME=1 -sINITIAL_MEMORY=67108864 \
        -o /probe/probe.mjs
COPY thread-name.cpp .
RUN --network=none ! em++ -pthread -fwasm-exceptions thread-name.cpp -o /work/thread-name.js \
        > /work/thread-name.log 2>&1 && \
    grep -Fq 'undefined symbol: pthread_setname_np' /work/thread-name.log && \
    grep -Fq 'undefined symbol: pthread_getname_np' /work/thread-name.log

FROM build AS bridge-inputs
# The exact Boost and PrusaSlicer source archives used by PrusaSlicer 2.9.8.
ADD --checksum=sha256:9effa3d7f9d92b8e33e2b41d82f4358f97ff7c588d5918720339f2b254d914c6 \
    https://github.com/boostorg/boost/releases/download/boost-1.83.0/boost-1.83.0.zip /work/boost.zip
ADD --checksum=sha256:3dfe9d342bd43423bce8e7e3adeb30b24208bbc318ecfc005ab9fe2a45f5d8c5 \
    https://codeload.github.com/prusa3d/PrusaSlicer/tar.gz/9d6d12461f0ac466fa3f923a266a6ba818ef464a /work/prusa.tgz
RUN --network=none LC_ALL=C.UTF-8 cmake -E tar xf boost.zip && \
    emcmake cmake -S boost-1.83.0 -B boost-out -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_POLICY_VERSION_MINIMUM=3.5 -DCMAKE_CXX_FLAGS="-pthread -fwasm-exceptions" \
        -DBUILD_SHARED_LIBS=OFF "-DBOOST_INCLUDE_LIBRARIES=thread;log" -DBUILD_TESTING=OFF \
        -DBOOST_CONTEXT_IMPLEMENTATION=ucontext -DBOOST_LOG_WITHOUT_SYSLOG=ON -DBOOST_LOG_WITHOUT_IPC=ON && \
    cmake --build boost-out -j4 --target boost_thread boost_log
RUN --network=none mkdir prusa generated && tar -xzf prusa.tgz --strip-components=1 -C prusa && \
    printf '%s\n' 'include(/work/prusa/version.inc)' \
        'configure_file(/work/prusa/src/libslic3r/libslic3r_version.h.in /work/generated/libslic3r_version.h @ONLY)' \
        >/work/version.cmake && cmake -P /work/version.cmake
FROM bridge-inputs AS bridge
COPY prusa-thread.cpp prusa-platform.cpp .
RUN --network=none --mount=from=bridge-inputs,source=/work/prusa,target=/upstream,readonly \
    set --; for tree in boost-1.83.0/libs/*/include boost-1.83.0/libs/*/*/include; do \
        if test -d "$tree/boost"; then set -- "$@" "-I$tree"; fi; \
    done; \
    em++ -O2 -std=c++17 -DNDEBUG -pthread -fwasm-exceptions -ffunction-sections -fdata-sections \
        "$@" -Itbb/include -Igenerated -I/upstream/src/libslic3r \
        -I/upstream/bundled_deps/localesutils -I/upstream/bundled_deps/fast_float -I/upstream/bundled_deps/semver \
        prusa-thread.cpp prusa-platform.cpp /upstream/src/libslic3r/Thread.cpp \
        /upstream/src/libslic3r/utils.cpp /upstream/bundled_deps/localesutils/LocalesUtils.cpp \
        boost-out/stage/lib/libboost_*.a out/clang*_32_release/libtbb.a \
        -Wl,--wrap=pthread_setname_np,--wrap=pthread_getname_np \
        -sENVIRONMENT=web,worker -sMODULARIZE=1 -sEXPORT_ES6=1 -sPROXY_TO_PTHREAD=1 \
        -sPTHREAD_POOL_SIZE=3 -sEXIT_RUNTIME=1 -sINITIAL_MEMORY=67108864 -o /probe/prusa.mjs

FROM bridge AS output-inputs
ADD --checksum=sha256:4815118c085ff1d5a21f62218a3b2ac62555e9b8d7bacd5093892398e7a92c4b \
    https://gitlab.com/libeigen/eigen/-/archive/3.3.7/eigen-3.3.7.zip /work/eigen.zip
ADD --checksum=sha256:d6d99e693366bc03897677650e8b2dfa76b5d6c54e2c9e70c03f0af821b0a52f \
    https://codeload.github.com/libjpeg-turbo/libjpeg-turbo/zip/refs/tags/3.0.1 /work/jpeg.zip
ADD --checksum=sha256:72af66d44fcc14c22013b46b814d5d2514673dda3d115e64b690c1ad636e7b17 \
    https://github.com/madler/zlib/releases/download/v1.3.1/zlib131.zip /work/zlib.zip
ADD --checksum=sha256:2e2db2366bdf36cb450f0b3229467cbc6ea81a8c690723e4227b0b46f92584fe \
    https://codeload.github.com/atomicobject/heatshrink/zip/refs/tags/v0.4.1 /work/heatshrink.zip
ADD --checksum=sha256:68f82acf1855227d0db8b2af847638dfba0973dab6f568ce879bbb418b732266 \
    https://codeload.github.com/prusa3d/libbgcode/zip/167c8e19a26e74de42bbb3622480ee04a9420394 /work/bgcode.zip
ADD --checksum=sha256:71642cb54658e98c8f07a0f0d08bf9766f1c3771496936f6014169d3726d9657 \
    https://codeload.github.com/USCiLab/cereal/zip/refs/tags/v1.3.0 /work/cereal.zip
ADD --checksum=sha256:e859938fbaee4b351bd8a8b3d3c7a75b40c36885ce00b73faa1ce0b98aa0ad34 \
    https://codeload.github.com/fltk/nanosvg/zip/abcd277ea45e9098bed752cf9c6875b533c0892f /work/nanosvg.zip
RUN --network=none unzip -q eigen.zip && unzip -q jpeg.zip && unzip -q zlib.zip && \
    unzip -q heatshrink.zip && unzip -q bgcode.zip && unzip -q cereal.zip && unzip -q nanosvg.zip && \
    mkdir headers && cp -r nanosvg-*/src headers/nanosvg && \
    emcmake cmake -S zlib-1.3.1 -B z-out -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_POLICY_VERSION_MINIMUM=3.5 -DZLIB_BUILD_EXAMPLES=OFF -DCMAKE_C_FLAGS=-pthread && \
    cmake --build z-out -j4 --target zlibstatic && \
    emcmake cmake -S libjpeg-turbo-3.0.1 -B jpeg-out -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_POLICY_VERSION_MINIMUM=3.5 -DENABLE_SHARED=OFF -DWITH_SIMD=OFF
RUN --network=none set -eu; mkdir -p /boost-headers/boost; \
    for tree in /work/boost-1.83.0/libs/*/include /work/boost-1.83.0/libs/*/*/include; do \
        if test -d "$tree/boost"; then cp -as "$tree/boost/." /boost-headers/boost/; fi; \
    done; \
    mkdir -p /wasm-deps/include /wasm-deps/lib && \
    cp zlib-1.3.1/zlib.h z-out/zconf.h /wasm-deps/include/ && cp z-out/libz.a /wasm-deps/lib/ && \
    cp prusa/deps/+heatshrink/CMakeLists.txt prusa/deps/+heatshrink/Config.cmake.in heatshrink-0.4.1/ && \
    emcmake cmake -S heatshrink-0.4.1 -B heat-out -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_C_FLAGS=-pthread -DCMAKE_INSTALL_PREFIX=/wasm-deps && \
    cmake --build heat-out -j4 --target install && \
    emcmake cmake -S libbgcode-* -B bg-out -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_CXX_FLAGS="-pthread -fwasm-exceptions" -DCMAKE_INSTALL_PREFIX=/wasm-deps \
        -DCMAKE_FIND_ROOT_PATH=/wasm-deps -DCMAKE_PREFIX_PATH=/wasm-deps -DZLIB_ROOT=/wasm-deps \
        -DBoost_NO_BOOST_CMAKE=ON -DBoost_INCLUDE_DIR=/boost-headers \
        -DLibBGCode_BUILD_TESTS=OFF -DLibBGCode_BUILD_CMD_TOOL=OFF -DLibBGCode_BUILD_WASM=OFF && \
    cmake --build bg-out -j4 --target install

FROM output-inputs AS output
COPY prusa-output.cpp .
RUN --network=none --mount=from=bridge-inputs,source=/work/prusa,target=/upstream,readonly \
    set -- -std=c++17 -O2 -DNDEBUG -pthread -fwasm-exceptions -DUSE_TBB -I/boost-headers \
        -DTBB_USE_CAPTURED_EXCEPTION=0 -Itbb/include -Igenerated -Ieigen-3.3.7 -Icereal-1.3.0/include -Iheaders \
        -I/wasm-deps/include -I/wasm-deps/include/LibBGCode \
        -Ilibjpeg-turbo-3.0.1 -Ijpeg-out -I/upstream/src -I/upstream/src/libseqarrange/include; \
    for dep in admesh ankerl libigl localesutils semver tcbspan qoi miniz; do \
        set -- "$@" "-I/upstream/bundled_deps/$dep"; \
    done; \
    em++ "$@" -c /upstream/src/libslic3r/GCode.cpp -o /work/GCode.o && \
    em++ "$@" -c /upstream/src/libslic3r/GCode/Thumbnails.cpp -o /work/Thumbnails.o && \
    em++ "$@" -c /upstream/src/libslic3r/GCode/GCodeProcessor.cpp -o /work/GCodeProcessor.o && \
    emnm -C --defined-only /work/GCode.o > /work/export-symbols && \
    grep -F ' T Slic3r::GCodeGenerator::do_export(' /work/export-symbols && \
    em++ "$@" -c prusa-output.cpp -o /work/prusa-output.o
RUN --network=none set -- libbgcode-*/tests/data/mini_cube_ps2.8.1.gcode; test "$#" -eq 1 && \
    em++ -O2 -pthread -fwasm-exceptions /work/prusa-output.o /work/GCodeProcessor.o \
        /wasm-deps/lib/libbgcode_*.a /wasm-deps/lib/libheatshrink_dynalloc.a /wasm-deps/lib/libz.a \
        -sENVIRONMENT=web,worker -sMODULARIZE=1 -sEXPORT_ES6=1 -sPROXY_TO_PTHREAD=1 \
        -sPTHREAD_POOL_SIZE=3 -sEXIT_RUNTIME=1 -sINITIAL_MEMORY=67108864 \
        --embed-file "$1@/fixture.gcode" -o /probe/output.mjs

FROM output AS rounding-inputs
ADD --checksum=sha256:29acaeee5a76a95029fac23131bb1c3a4a75df9a0e7e43b465a1f32d0628f45d \
    https://codeload.github.com/CGAL/cgal/zip/refs/tags/v5.6.2 /work/cgal.zip
RUN --network=none unzip -q cgal.zip

FROM rounding-inputs AS rounding
COPY cgal-rounding.cpp cgal-interval.hpp .
RUN --network=none --mount=from=rounding-inputs,source=/work/cgal-5.6.2,target=/cgal,readonly \
    set -- -O2 -DNDEBUG -std=c++17 -frounding-math -I/boost-headers; \
    for tree in /cgal/*/include; do set -- "$@" "-I$tree"; done; \
    c++ "$@" cgal-rounding.cpp -o /work/cgal-rounding-native && /work/cgal-rounding-native && \
    em++ "$@" -pthread -fwasm-exceptions cgal-rounding.cpp \
        -sENVIRONMENT=web,worker -sMODULARIZE=1 -sEXPORT_ES6=1 -sPROXY_TO_PTHREAD=1 \
        -sPTHREAD_POOL_SIZE=1 -sEXIT_RUNTIME=1 -sINITIAL_MEMORY=67108864 -o /probe/cgal-rounding.mjs

FROM rounding-inputs AS geometry-inputs
ADD --checksum=sha256:eae9326beb4158c386e39a356818031bd28f3124cf915f8c5b1dc4c7a36b4d7c \
    https://ftp.gnu.org/gnu/gmp/gmp-6.2.1.tar.bz2 /work/gmp.tar.bz2
ADD --checksum=sha256:b9df93635b20e4089c29623b19420c4ac848a1b29df1cfd59f26cab0d2666aa0 \
    https://www.mpfr.org/mpfr-4.2.1/mpfr-4.2.1.tar.bz2 /work/mpfr.tar.bz2
COPY geometry/build-multiprecision.sh .

FROM geometry-inputs AS geometry-native
ADD --checksum=sha256:e236ea3a1ccf5f6c270b1c4bb60726f371fa49459a8eaaebc90b216b328daf2b \
    https://ftp.gnu.org/gnu/m4/m4-1.4.20.tar.xz /work/m4.tar.xz
RUN --network=none tar -xJf m4.tar.xz && cd m4-1.4.20 && \
    ./configure --prefix=/usr/local && make -j3 install
RUN --network=none sh build-multiprecision.sh native
RUN --network=none cmake -S tbb -B tbb-native -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_INSTALL_PREFIX=/geometry-deps/native -DBUILD_SHARED_LIBS=OFF \
        -DTBB_TEST=OFF -DTBB_STRICT=OFF -DTBB_DISABLE_HWLOC_AUTOMATIC_SEARCH=ON \
        -DTBBMALLOC_PROXY_BUILD=OFF && cmake --build tbb-native -j3 --target install
COPY cgal-interval.hpp .
COPY geometry/CMakeLists.txt geometry/probe.cpp /work/geometry/
RUN --network=none --mount=from=bridge-inputs,source=/work/prusa,target=/upstream,readonly \
    --mount=from=rounding-inputs,source=/work/cgal-5.6.2,target=/cgal,readonly \
    cmake -S geometry -B geometry-build -DCMAKE_BUILD_TYPE=Release -DCGAL_DIR=/cgal \
        -DCMAKE_PREFIX_PATH=/geometry-deps/native -DBoost_NO_BOOST_CMAKE=ON \
        -DBoost_INCLUDE_DIR=/boost-headers && cmake --build geometry-build -j2 && \
    ./geometry-build/prusa-geometry > /probe/prusa-geometry-native.txt

FROM geometry-inputs AS geometry-wasm
RUN --network=none sh build-multiprecision.sh wasm
RUN --network=none cmake -S tbb -B out -DCMAKE_INSTALL_PREFIX=/geometry-deps/wasm \
        -DTBBMALLOC_PROXY_BUILD=OFF && cmake --build out -j3 --target install
COPY cgal-interval.hpp .
COPY geometry/CMakeLists.txt geometry/probe.cpp /work/geometry/
RUN --network=none --mount=from=bridge-inputs,source=/work/prusa,target=/upstream,readonly \
    --mount=from=rounding-inputs,source=/work/cgal-5.6.2,target=/cgal,readonly \
    emcmake cmake -S geometry -B geometry-build -DCMAKE_BUILD_TYPE=Release -DCGAL_DIR=/cgal \
        -DCMAKE_FIND_ROOT_PATH=/geometry-deps/wasm -DCMAKE_PREFIX_PATH=/geometry-deps/wasm \
        -DBoost_NO_BOOST_CMAKE=ON -DBoost_INCLUDE_DIR=/boost-headers && cmake --build geometry-build -j2 && \
    cp geometry-build/prusa-geometry.mjs geometry-build/prusa-geometry.wasm /probe/

FROM scratch AS artifacts
COPY --from=rounding /probe/ /
COPY --from=geometry-wasm /probe/prusa-geometry.* /
COPY --from=geometry-native /probe/prusa-geometry-native.txt /
