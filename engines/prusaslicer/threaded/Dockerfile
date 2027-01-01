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

FROM scratch AS artifacts
COPY --from=bridge /probe/ /
