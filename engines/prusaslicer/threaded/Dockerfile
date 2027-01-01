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

FROM geometry-inputs AS wasm-geometry-deps
RUN --network=none sh build-multiprecision.sh wasm
RUN --network=none cmake -S tbb -B out -DCMAKE_INSTALL_PREFIX=/geometry-deps/wasm \
        -DTBBMALLOC_PROXY_BUILD=OFF && cmake --build out -j3 --target install

FROM wasm-geometry-deps AS geometry-wasm
COPY cgal-interval.hpp .
COPY geometry/CMakeLists.txt geometry/probe.cpp /work/geometry/
RUN --network=none --mount=from=bridge-inputs,source=/work/prusa,target=/upstream,readonly \
    --mount=from=rounding-inputs,source=/work/cgal-5.6.2,target=/cgal,readonly \
    emcmake cmake -S geometry -B geometry-build -DCMAKE_BUILD_TYPE=Release -DCGAL_DIR=/cgal \
        -DCMAKE_FIND_ROOT_PATH=/geometry-deps/wasm -DCMAKE_PREFIX_PATH=/geometry-deps/wasm \
        -DBoost_NO_BOOST_CMAKE=ON -DBoost_INCLUDE_DIR=/boost-headers && cmake --build geometry-build -j2 && \
    cp geometry-build/prusa-geometry.mjs geometry-build/prusa-geometry.wasm /probe/

FROM wasm-geometry-deps AS engine-z3
ADD --checksum=sha256:5072309889a8fe73381303949114391ae2c976b7df64886f4cbdae349dd39cae \
    https://codeload.github.com/Z3Prover/z3/zip/refs/tags/z3-4.15.1 /work/z3.zip
RUN --network=none unzip -q z3.zip && emcmake cmake -S z3-z3-4.15.1 -B z3-out \
        -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/wasm-deps \
        -DCMAKE_CXX_FLAGS="-pthread -fwasm-exceptions" \
        -DZ3_INCLUDE_GIT_HASH=OFF -DZ3_INCLUDE_GIT_DESCRIBE=OFF -DZ3_USE_LIB_GMP=OFF \
        -DZ3_BUILD_LIBZ3_SHARED=OFF -DZ3_ENABLE_EXAMPLE_TARGETS=OFF \
        -DZ3_BUILD_EXECUTABLE=OFF -DZ3_BUILD_TEST_EXECUTABLES=OFF && \
    cmake --build z3-out -j4 --target install

FROM wasm-geometry-deps AS engine-runtime
# 1.83's QVM headers are refused by this Clang (missing template arguments).
# Evaluate the first fixed upstream release consistently, not a local edit.
ADD --checksum=sha256:7da75f171837577a52bbf217e17f8ea576c7c246e4594d617bfde7fafd408be5 \
    https://github.com/boostorg/boost/releases/download/boost-1.87.0/boost-1.87.0-cmake.tar.xz /work/boost-engine.tar.xz
RUN --network=none mkdir -p boost-engine /engine-boost-headers/boost && \
    tar -xJf boost-engine.tar.xz --strip-components=1 -C boost-engine && \
    for tree in /work/boost-engine/libs/*/include /work/boost-engine/libs/*/*/include; do \
        if test -d "$tree/boost"; then cp -as "$tree/boost/." /engine-boost-headers/boost/; fi; \
    done
RUN --network=none emcmake cmake -S boost-engine -B boost-full \
        -DCMAKE_INSTALL_PREFIX=/wasm-deps -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_POLICY_VERSION_MINIMUM=3.5 -DCMAKE_CXX_FLAGS="-pthread -fwasm-exceptions" \
        -DBUILD_SHARED_LIBS=OFF -DBUILD_TESTING=OFF -DBOOST_CONTEXT_IMPLEMENTATION=ucontext \
        -DBOOST_LOG_WITHOUT_SYSLOG=ON -DBOOST_LOG_WITHOUT_IPC=ON \
        "-DBOOST_INCLUDE_LIBRARIES=system;filesystem;thread;log;locale;regex;chrono;atomic;date_time;iostreams;nowide" && \
    cmake --build boost-full -j4 --target install
RUN --network=none emcmake cmake -S libbgcode-* -B engine-bg-out -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_CXX_FLAGS="-pthread -fwasm-exceptions" -DCMAKE_INSTALL_PREFIX=/wasm-deps \
        -DCMAKE_FIND_ROOT_PATH=/wasm-deps -DCMAKE_PREFIX_PATH=/wasm-deps -DZLIB_ROOT=/wasm-deps \
        -DBoost_NO_BOOST_CMAKE=ON -DBoost_INCLUDE_DIR=/engine-boost-headers \
        -DLibBGCode_BUILD_TESTS=OFF -DLibBGCode_BUILD_CMD_TOOL=OFF -DLibBGCode_BUILD_WASM=OFF && \
    cmake --build engine-bg-out -j4 --target install
ADD --checksum=sha256:53986fd04210b3d94124b7967c857f9766353e576a69595a9393999e0712c035 \
    https://codeload.github.com/Blosc/c-blosc/zip/8724c06e3da90f10986a253814af18ca081d8de0 /work/blosc.zip
ADD --checksum=sha256:098c67620a3884b7c09775e5819e88ff09e6c69b09c07695a4301f77f9382664 \
    https://codeload.github.com/prusa3d/openvdb/zip/339ee88230da33e3fefb133d8c1a9e16bef09144 /work/openvdb.zip
RUN --network=none unzip -q blosc.zip && emcmake cmake -S c-blosc-* -B blosc-out \
        -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/wasm-deps \
        -DCMAKE_FIND_ROOT_PATH=/wasm-deps -DCMAKE_PREFIX_PATH=/wasm-deps \
        -DCMAKE_C_FLAGS=-pthread -DCMAKE_CXX_FLAGS="-pthread -fwasm-exceptions" \
        -DBUILD_STATIC=ON -DBUILD_SHARED=OFF -DBUILD_TESTS=OFF -DBUILD_BENCHMARKS=OFF \
        -DPREFER_EXTERNAL_ZLIB=ON && cmake --build blosc-out -j3 --target install
RUN --network=none unzip -q openvdb.zip && emcmake cmake -S openvdb-* -B volume-out \
        -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/wasm-deps \
        -DCMAKE_FIND_ROOT_PATH="/wasm-deps;/geometry-deps/wasm" \
        -DCMAKE_PREFIX_PATH="/wasm-deps;/geometry-deps/wasm" -DCMAKE_FIND_PACKAGE_PREFER_CONFIG=ON \
        -DCMAKE_CXX_FLAGS="-pthread -fwasm-exceptions -I/engine-boost-headers" \
        -DOPENVDB_CORE_STATIC=ON -DOPENVDB_CORE_SHARED=OFF -DOPENVDB_BUILD_BINARIES=OFF \
        -DOPENVDB_ENABLE_RPATH=OFF -DUSE_BLOSC=ON -DUSE_PKGCONFIG=OFF \
        -DDISABLE_DEPENDENCY_VERSION_CHECKS=ON && cmake --build volume-out -j4 --target install

FROM engine-runtime AS engine-support
ADD --checksum=sha256:8851e199d763dc785277d6d414ed3e70ff683915158b51b8d8781df0e3af950a \
    https://codeload.github.com/libexpat/libexpat/zip/refs/tags/R_2_4_3 /work/expat.zip
ADD --checksum=sha256:7bd9b5ffae01e69c2ead52f9a9b688af6c65f9a1da05da0a170fa20d81404c06 \
    https://codeload.github.com/qhull/qhull/zip/refs/tags/v8.1-alpha3 /work/qhull.zip
ADD --checksum=sha256:c6dd7a5701fff8ad5ebb45a3dc8e757e61d52658de3918e38bab233e7fd3b4ae \
    https://codeload.github.com/stevengj/nlopt/tar.gz/refs/tags/v2.5.0 /work/nlopt.tgz
ADD --checksum=sha256:34660b5e9a407195d55e8da705ed26cc6d175ce5a6b1fb957e701fb4d5b04022 \
    https://codeload.github.com/nlohmann/json/zip/refs/tags/v3.12.0 /work/json.zip
COPY engine/build-deps.sh .
RUN --network=none sh build-deps.sh
ADD --checksum=sha256:3d22d46c566b1761a0e15ea397589b3a5f36ac09b7c785382e6470156c04247f \
    https://codeload.github.com/glennrp/libpng/zip/refs/tags/v1.6.35 /work/png.zip
RUN --network=none unzip -q png.zip && emcmake cmake -S libpng-1.6.35 -B png-out \
        -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/wasm-deps \
        -DCMAKE_FIND_ROOT_PATH=/wasm-deps -DCMAKE_PREFIX_PATH=/wasm-deps \
        -DCMAKE_C_FLAGS="-pthread -fwasm-exceptions" \
        -DZLIB_ROOT=/wasm-deps -DM_LIBRARY=m -DPNG_SHARED=OFF -DPNG_STATIC=ON \
        -DPNG_TESTS=OFF -DPNG_EXECUTABLES=OFF && cmake --build png-out -j3 --target install

FROM engine-support AS engine-deps
COPY --from=engine-z3 /wasm-deps/lib/cmake/z3/ /wasm-deps/lib/cmake/z3/
COPY --from=engine-z3 /wasm-deps/lib/libz3.a /wasm-deps/lib/
COPY --from=engine-z3 /wasm-deps/include/z3*.h /wasm-deps/include/

FROM bridge-inputs AS engine-source
COPY engine/headless-wasm.patch .
RUN --network=none git -C prusa apply --check /work/headless-wasm.patch && \
    git -C prusa apply /work/headless-wasm.patch

FROM engine-deps AS engine-configure
COPY prusa-platform.cpp .
COPY engine/Z3Config.cmake /work/z3-compat/
COPY engine/FindOpenVDB.cmake /work/openvdb-compat/
RUN --network=none --mount=from=engine-source,source=/work/prusa,target=/upstream,readonly \
    --mount=from=rounding-inputs,source=/work/cgal-5.6.2,target=/cgal,readonly \
    c++ -O2 -std=c++17 /upstream/build-utils/encoding-check.cpp -o /work/encoding-check && \
    emcmake cmake -S /upstream -B /work/engine-build -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_FIND_ROOT_PATH="/wasm-deps;/geometry-deps/wasm" \
        -DCMAKE_PREFIX_PATH="/wasm-deps;/geometry-deps/wasm" \
        -DCMAKE_C_FLAGS="-pthread -fwasm-exceptions" \
        -DCMAKE_CXX_FLAGS="-pthread -fwasm-exceptions -I/engine-boost-headers" \
        -DCMAKE_EXE_LINKER_FLAGS="-pthread -fwasm-exceptions -sENVIRONMENT=web,worker -sMODULARIZE=1 -sEXPORT_ES6=1 -sPROXY_TO_PTHREAD=1 -sPTHREAD_POOL_SIZE=4 -sEXIT_RUNTIME=1 -sALLOW_MEMORY_GROWTH=1 -sINITIAL_MEMORY=134217728 -sMAXIMUM_MEMORY=536870912 -sEXPORTED_RUNTIME_METHODS=FS,callMain" \
        -DPRUSA_WASM_PLATFORM_SOURCE=/work/prusa-platform.cpp -DPRUSA_WASM_ENCODING_CHECK=/work/encoding-check \
        -DCGAL_DIR=/cgal -DZ3_DIR=/work/z3-compat \
        -DOPENVDB_FIND_MODULE_PATH=/work/openvdb-compat -DUSE_PKGCONFIG=OFF -DUSE_ZLIB=ON \
        -DSLIC3R_GUI=OFF -DSLIC3R_STATIC=ON -DSLIC3R_BUILD_TESTS=OFF -DSLIC3R_PCH=OFF \
        -DSLIC3R_ENABLE_FORMAT_STEP=OFF -DSLIC3R_DESKTOP_INTEGRATION=OFF

FROM engine-configure AS engine-build
RUN --network=none --mount=from=engine-source,source=/work/prusa,target=/upstream,readonly \
    --mount=from=rounding-inputs,source=/work/cgal-5.6.2,target=/cgal,readonly \
    cmake --build /work/engine-build -j4 --target PrusaSlicer

FROM scratch AS engine-artifacts
COPY --from=engine-build /work/engine-build/src/prusa-slicer.mjs /work/engine-build/src/prusa-slicer.wasm /
COPY --from=engine-source /work/prusa/resources/profiles/PrusaResearch.ini /

FROM scratch AS artifacts
COPY --from=rounding /probe/ /
COPY --from=geometry-wasm /probe/prusa-geometry.* /
COPY --from=geometry-native /probe/prusa-geometry-native.txt /
