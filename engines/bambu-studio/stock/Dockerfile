# syntax=docker/dockerfile:1@sha256:572cebbc2b15e6f84c077742952674889cb63cd5e9b80abdffcbe587b6f19183
ARG TARGETARCH
FROM emscripten/emsdk@sha256:ee03ae8611b1f71584b8419bb0edcecbde7c1003a6d45269049bbb51df1227bd AS sdk-arm64
FROM emscripten/emsdk@sha256:d4d9b9a07e28f8795ebca83b4b3bf98febb65f956e1364ac32483eea3d99bd8f AS sdk-amd64
FROM sdk-${TARGETARCH} AS inputs
ARG BUILDPLATFORM
ARG TARGETPLATFORM
ARG TARGETARCH
WORKDIR /work
RUN --network=none test "$BUILDPLATFORM" = "$TARGETPLATFORM" && \
    test "$(dpkg --print-architecture)" = "$TARGETARCH" && \
    test "$(em++ -dumpversion)" = 6.0.10
ADD --checksum=sha256:0b867d2ea5efdc0a832274a4c3942d1200368aab7726def09d48b9f1d71f9e8c \
    https://codeload.github.com/bambulab/BambuStudio/tar.gz/7aff212e8ab491fb29065973e65de5e5fe0918b8 /work/source.tgz
ADD --checksum=sha256:4d27e9efed0f6f152dc28db6430b9d3dfb40c0345da7342eaa5a987dde57bd95 \
    https://github.com/boostorg/boost/releases/download/boost-1.84.0/boost-1.84.0.tar.gz /work/boost.tgz
ADD --checksum=sha256:83ea786c964a384dd72534f9854b419716f412f9d43c0be88d41874763e7bb47 \
    https://codeload.github.com/uxlfoundation/oneTBB/zip/refs/tags/v2021.5.0 /work/tbb.zip
ADD --checksum=sha256:71642cb54658e98c8f07a0f0d08bf9766f1c3771496936f6014169d3726d9657 \
    https://codeload.github.com/USCiLab/cereal/zip/refs/tags/v1.3.0 /work/cereal.zip
ADD --checksum=sha256:28334f0e98f1b1629799783e9b4d21e05349d89e695809d7e6dfa45ea43e1dbc \
    https://codeload.github.com/Open-Cascade-SAS/OCCT/zip/refs/tags/V7_6_0 /work/occt.zip
ADD --checksum=sha256:8c776993154652d0bb393f506d850b811517c8bd8d24b1008aef57fbe55d3f31 \
    https://codeload.github.com/openssl/openssl/tar.gz/refs/tags/openssl-3.1.2 /work/openssl.tgz
RUN --network=none mkdir /vendor generated && \
    tar -xzf source.tgz --strip-components=1 -C /vendor --wildcards '*/src/*' '*/deps/EXPAT/expat/*' '*/version.inc' && \
    LC_ALL=C.UTF-8 cmake -E tar xf boost.tgz && \
    unzip -q tbb.zip && unzip -q cereal.zip && unzip -q occt.zip && \
    tar -xzf openssl.tgz && cd openssl-openssl-3.1.2 && \
    perl Configure linux-generic32 no-asm no-shared && make -j2 build_generated
RUN --network=none printf '%s\n' \
    'set(BBL_RELEASE_TO_PUBLIC 1)' 'set(BBL_INTERNAL_TESTING 0)' 'include(/vendor/version.inc)' \
    'configure_file(/vendor/src/libslic3r/libslic3r_version.h.in /work/generated/libslic3r_version.h @ONLY)' \
    > version.cmake && cmake -P version.cmake

FROM inputs AS compile
RUN --network=none --mount=from=inputs,source=/vendor,target=/upstream,readonly \
    set -- -std=c++17 -O2 -DNDEBUG -pthread -fwasm-exceptions -DUSE_TBB -DTBB_USE_CAPTURED_EXCEPTION=0 \
        -I/work/generated -I/work/oneTBB-2021.5.0/include -I/work/cereal-1.3.0/include \
        -I/work/openssl-openssl-3.1.2/include -I/upstream/deps/EXPAT/expat -I/upstream/src -I/upstream/src/libslic3r; \
    for lib in /work/boost-1.84.0/libs/*/include /work/boost-1.84.0/libs/*/*/include /work/OCCT-7_6_0/src/*; do \
        if test -d "$lib"; then set -- "$@" "-I$lib"; fi; \
    done; \
    for lib in eigen admesh ankerl fast_float libigl libnest2d/include miniz semver; do \
        set -- "$@" "-I/upstream/src/$lib"; \
    done; \
    em++ "$@" -c /upstream/src/libslic3r/Format/bbs_3mf.cpp -o /work/bbs_3mf.o && \
    emnm -C --defined-only /work/bbs_3mf.o > /work/symbols && \
    mkdir /evidence && \
    grep -F ' T Slic3r::store_bbs_3mf(' /work/symbols > /evidence/symbol.txt && \
    sha256sum bbs_3mf.o > /evidence/object.sha256 && \
    em++ "$@" -c /upstream/src/libslic3r/Model.cpp -o /work/Model.o && \
    em++ "$@" -c /upstream/src/libslic3r/Format/STEP.cpp -o /work/STEP.o

FROM compile AS archive-deps
COPY archive.cpp .
RUN --network=none --mount=from=inputs,source=/vendor,target=/upstream,readonly \
    emcc -O2 -pthread -fwasm-exceptions -c /upstream/src/miniz/miniz.c -o miniz.o && \
    em++ -std=c++17 -O2 -pthread -fwasm-exceptions -I/upstream/src/miniz \
        -c /upstream/src/libslic3r/miniz_extension.cpp -o miniz_extension.o && \
    em++ -std=c++17 -O2 -pthread -fwasm-exceptions -I/upstream/src/miniz \
        -I/upstream/src/libslic3r archive.cpp miniz_extension.o miniz.o \
        -sENVIRONMENT=node -sEXIT_RUNTIME=1 -sINITIAL_MEMORY=67108864 -o archive.cjs && \
    node archive.cjs > /evidence/archive.txt && \
    /emsdk/upstream/bin/wasm-ld -r bbs_3mf.o Model.o STEP.o miniz_extension.o miniz.o -o archive-units.o && \
    emnm -C --defined-only archive-units.o > /work/combined-symbols && \
    grep -F ' T Slic3r::Model::get_backup_path(' /work/combined-symbols && \
    grep -F ' T Slic3r::remove_backup(' /work/combined-symbols && \
    sha256sum archive-units.o >> /evidence/object.sha256

FROM inputs AS tbb-wasm-source
ADD --checksum=sha256:fc10ae1b4e53b79921b9c45994a4552d1bc5581c4827ccb19b6b6f88aac1998d \
    https://codeload.github.com/uxlfoundation/oneTBB/zip/ffcea93a2c43897055bc98b8df296ced0a5faa45 /work/tbb-wasm.zip
RUN --network=none unzip -q tbb-wasm.zip && mv oneTBB-ffcea93a2c43897055bc98b8df296ced0a5faa45 tbb-wasm

FROM inputs AS thread-deps
# The Bambu oneTBB pin is the same one that fails under Emscripten in the
# Prusa probe. Keep a control, then use a released upstream WASM candidate.
RUN --network=none emcmake cmake -S oneTBB-2021.5.0 -B tbb-stock \
        -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_FLAGS="-pthread -fwasm-exceptions" \
        -DTBB_TEST=OFF -DTBB_STRICT=OFF -DTBB_DISABLE_HWLOC_AUTOMATIC_SEARCH=ON -DBUILD_SHARED_LIBS=OFF && \
    ! cmake --build tbb-stock -j2 --target tbb > /work/tbb-stock.log 2>&1 && \
    grep -Fq "unsupported option '-mrtm' for target 'wasm32-unknown-emscripten'" /work/tbb-stock.log && \
    grep -Fq "unsupported option '-mwaitpkg' for target 'wasm32-unknown-emscripten'" /work/tbb-stock.log
COPY --from=tbb-wasm-source /work/tbb-wasm /work/tbb-wasm
RUN --network=none emcmake cmake -S tbb-wasm -B tbb-out -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_CXX_FLAGS="-pthread -fwasm-exceptions" -DTBB_TEST=OFF -DTBB_STRICT=OFF \
        -DTBB_DISABLE_HWLOC_AUTOMATIC_SEARCH=ON -DBUILD_SHARED_LIBS=OFF && \
    cmake --build tbb-out -j4 --target tbb
RUN --network=none emcmake cmake -S boost-1.84.0 -B boost-out -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_POLICY_VERSION_MINIMUM=3.5 -DCMAKE_CXX_FLAGS="-pthread -fwasm-exceptions" \
        -DBUILD_SHARED_LIBS=OFF "-DBOOST_INCLUDE_LIBRARIES=thread;filesystem" -DBUILD_TESTING=OFF && \
    cmake --build boost-out -j4 --target boost_thread boost_filesystem

FROM thread-deps AS thread-check
COPY thread.cpp thread-platform.cpp .
RUN --network=none --mount=from=inputs,source=/vendor,target=/upstream,readonly \
    set -- -std=c++17 -O2 -DNDEBUG -pthread -fwasm-exceptions -ffunction-sections -fdata-sections \
        -I/work/generated -I/work/tbb-wasm/include -I/upstream/src -I/upstream/src/libslic3r \
        -I/upstream/src/eigen -I/upstream/src/semver -I/work/openssl-openssl-3.1.2/include; \
    for lib in /work/boost-1.84.0/libs/*/include /work/boost-1.84.0/libs/*/*/include; do \
        if test -d "$lib"; then set -- "$@" "-I$lib"; fi; \
    done; \
    em++ "$@" -c /upstream/src/libslic3r/Thread.cpp -o /work/Thread.o && \
    em++ "$@" -c thread.cpp -o /work/thread.o && \
    ! em++ -pthread -fwasm-exceptions Thread.o thread.o boost-out/stage/lib/libboost_*.a \
        tbb-out/clang*_32_release/libtbb.a -o unsupported.js > /work/thread-names.log 2>&1 && \
    grep -Fq 'undefined symbol: pthread_setname_np' /work/thread-names.log && \
    grep -Fq 'undefined symbol: pthread_getname_np' /work/thread-names.log && \
    em++ -O2 -pthread -fwasm-exceptions Thread.o thread.o thread-platform.cpp \
        boost-out/stage/lib/libboost_*.a tbb-out/clang*_32_release/libtbb.a \
        -Wl,--wrap=pthread_setname_np,--wrap=pthread_getname_np \
        -sENVIRONMENT=node -sPROXY_TO_PTHREAD=1 -sPTHREAD_POOL_SIZE=3 \
        -sEXIT_RUNTIME=1 -sINITIAL_MEMORY=67108864 -o thread.cjs && \
    mkdir /evidence && timeout 25 node thread.cjs > /evidence/thread.txt

FROM inputs AS cad-fonts
# OpenCascade combines C++ exceptions and setjmp. Use Emscripten's JS
# exception and longjmp support only in this standalone CAD probe.
ARG CAD_WASM_FLAGS="-pthread -fexceptions -sSUPPORT_LONGJMP=emscripten"
# XCAF pulls in TKService. Retain the stock FreeType dependency so the
# pinned OpenCascade sources need no no-FreeType patch.
ADD --checksum=sha256:0e72cae32751598d126cfd4bceda909f646b7231ab8c52e28abb686c20a2bea1 \
    https://codeload.github.com/freetype/freetype/tar.gz/refs/tags/VER-2-12-1 /work/freetype.tgz
RUN --network=none tar -xzf freetype.tgz && \
    emcmake cmake -S freetype-VER-2-12-1 -B freetype-out -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_INSTALL_PREFIX=/work/cad-prefix -DBUILD_SHARED_LIBS=OFF \
        -DCMAKE_C_FLAGS="$CAD_WASM_FLAGS" -DFT_DISABLE_ZLIB=ON -DFT_DISABLE_BZIP2=ON \
        -DFT_DISABLE_PNG=ON -DFT_DISABLE_HARFBUZZ=ON -DFT_DISABLE_BROTLI=ON && \
    cmake --build freetype-out -j4 --target install

FROM cad-fonts AS cad-deps
# Build the stock STEP reader and mesher dependency closure, not viewer,
# desktop integration, or the whole OpenCascade distribution.
RUN --network=none --mount=from=inputs,source=/work/OCCT-7_6_0,target=/occt,readonly \
    emcmake cmake -S /occt -B /work/cad-out -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_C_FLAGS="$CAD_WASM_FLAGS" -DCMAKE_CXX_FLAGS="$CAD_WASM_FLAGS" \
        -DBUILD_LIBRARY_TYPE=Static "-DBUILD_ADDITIONAL_TOOLKITS=TKXDESTEP;TKPrim;TKMesh" \
        -DBUILD_MODULE_FoundationClasses=OFF -DBUILD_MODULE_ModelingData=OFF \
        -DBUILD_MODULE_ModelingAlgorithms=OFF -DBUILD_MODULE_Visualization=OFF \
        -DBUILD_MODULE_ApplicationFramework=OFF -DBUILD_MODULE_DataExchange=OFF -DBUILD_MODULE_Draw=OFF \
        -DUSE_TBB=OFF -DUSE_FREETYPE=ON -DUSE_TK=OFF -DUSE_XLIB=OFF \
        -D3RDPARTY_FREETYPE_DIR=/work/cad-prefix \
        -D3RDPARTY_FREETYPE_INCLUDE_DIR_ft2build=/work/cad-prefix/include/freetype2 \
        -D3RDPARTY_FREETYPE_INCLUDE_DIR_freetype2=/work/cad-prefix/include/freetype2 \
        -D3RDPARTY_FREETYPE_LIBRARY=/work/cad-prefix/lib/libfreetype.a && \
    cmake --build /work/cad-out -j6

FROM cad-deps AS cad-check
COPY cad.cpp cad-box.hpp .
RUN --network=none --mount=from=inputs,source=/work/OCCT-7_6_0,target=/occt,readonly \
    set -- -std=c++17 -O2 $CAD_WASM_FLAGS; \
    for headers in /occt/src/*; do if test -d "$headers"; then set -- "$@" "-I$headers"; fi; done; \
    em++ "$@" cad.cpp -Wl,--start-group /work/cad-out/*/*/lib/libTK*.a \
        /work/cad-prefix/lib/libfreetype.a -Wl,--end-group \
        -sENVIRONMENT=node -sINITIAL_MEMORY=134217728 -sEXIT_RUNTIME=1 -o cad.cjs && \
    mkdir /evidence && timeout 30 node cad.cjs > /evidence/cad.txt

FROM cad-deps AS step-deps
# Boost.Log's CMake dependency on Asio pulls in Context. The default Context
# build assembles i386 code for wasm32; select its upstream C++ backend.
# The STEP executable does not use context switching.
RUN --network=none emcmake cmake -S boost-1.84.0 -B boost-step -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_POLICY_VERSION_MINIMUM=3.5 -DCMAKE_CXX_FLAGS="$CAD_WASM_FLAGS" \
        -DBUILD_SHARED_LIBS=OFF "-DBOOST_INCLUDE_LIBRARIES=log;thread;filesystem" \
        -DBUILD_TESTING=OFF -DBOOST_CONTEXT_IMPLEMENTATION=ucontext && \
    cmake --build boost-step -j4 --target boost_log boost_thread boost_filesystem

FROM step-deps AS cad-bambu-units
COPY --from=tbb-wasm-source /work/tbb-wasm /work/tbb-wasm
RUN --network=none --mount=from=inputs,source=/vendor,target=/upstream,readonly \
    --mount=from=inputs,source=/work/OCCT-7_6_0,target=/occt,readonly <<'SH'
set -eu
set -- -std=c++17 -O2 -DNDEBUG $CAD_WASM_FLAGS -ffunction-sections -fdata-sections \
    -DUSE_TBB -DTBB_USE_CAPTURED_EXCEPTION=0 -I/work/generated \
    -I/upstream/src -I/upstream/src/libslic3r -I/upstream/deps/EXPAT/expat \
    -I/work/cereal-1.3.0/include -I/work/tbb-wasm/include \
    -I/work/openssl-openssl-3.1.2/include
for dir in /occt/src/* /work/boost-1.84.0/libs/*/include /work/boost-1.84.0/libs/*/*/include; do
    if test -d "$dir"; then set -- "$@" "-I$dir"; fi
done
for lib in eigen admesh ankerl fast_float libigl libnest2d/include miniz semver; do
    set -- "$@" "-I/upstream/src/$lib"
done
printf '%s\n' "$@" > cad-bambu-flags.rsp
for unit in Format/STEP Log LogSink utils; do
    em++ "$@" -c "/upstream/src/libslic3r/$unit.cpp" -o "${unit##*/}.o"
done
SH

FROM cad-bambu-units AS step-check
COPY step.cpp cad-box.hpp .
RUN --network=none --mount=from=inputs,source=/vendor,target=/upstream,readonly \
    --mount=from=inputs,source=/work/OCCT-7_6_0,target=/occt,readonly \
    em++ @cad-bambu-flags.rsp step.cpp STEP.o Log.o LogSink.o utils.o \
    -Wl,--start-group /work/cad-out/*/*/lib/libTK*.a /work/cad-prefix/lib/libfreetype.a \
    /work/boost-step/stage/lib/libboost_*.a -Wl,--end-group \
    -sENVIRONMENT=node -sPROXY_TO_PTHREAD=1 -sPTHREAD_POOL_SIZE=4 \
    -sEXIT_RUNTIME=1 -sINITIAL_MEMORY=134217728 -o step.cjs && \
    mkdir /evidence && timeout 35 node step.cjs > /evidence/step.txt

FROM cad-bambu-units AS backup-units
RUN --network=none emcmake cmake -S tbb-wasm -B tbb-cad -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_CXX_FLAGS="$CAD_WASM_FLAGS" -DTBB_TEST=OFF -DTBB_STRICT=OFF \
        -DTBB_DISABLE_HWLOC_AUTOMATIC_SEARCH=ON -DBUILD_SHARED_LIBS=OFF && \
    cmake --build tbb-cad -j4 --target tbb
RUN --network=none --mount=from=inputs,source=/vendor,target=/upstream,readonly \
    --mount=from=inputs,source=/work/OCCT-7_6_0,target=/occt,readonly <<'SH'
set -eu
printf '%s\n' Config PrintConfig Geometry Polygon Time PerfTrace Format/bbs_3mf Model ObjectID miniz_extension |
    xargs -P4 -I UNIT sh -c 'em++ @cad-bambu-flags.rsp -c "/upstream/src/libslic3r/$1.cpp" -o "${1##*/}.o"' sh UNIT
# The upstream file uses std::stringstream but does not include <sstream>.
em++ @cad-bambu-flags.rsp -include sstream -c /upstream/src/libslic3r/LocalesUtils.cpp -o LocalesUtils.o
emcc -O2 $CAD_WASM_FLAGS -c /upstream/src/miniz/miniz.c -o miniz.o
SH

FROM backup-units AS backup-geometry
ADD --checksum=sha256:5287f5edd6a0372588f5d6640799086a4033d89d19711023ef8229dd9301d69b \
    https://codeload.github.com/qhull/qhull/zip/refs/tags/v8.0.1 /work/qhull.zip
RUN --network=none unzip -q qhull.zip && \
    emcmake cmake -S qhull-8.0.1 -B qhull-out -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
        -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_FLAGS="$CAD_WASM_FLAGS" -DCMAKE_C_FLAGS="$CAD_WASM_FLAGS" && \
    cmake --build qhull-out -j4 --target qhullcpp qhullstatic_r
RUN --network=none --mount=from=inputs,source=/vendor,target=/upstream,readonly \
    --mount=from=inputs,source=/work/OCCT-7_6_0,target=/occt,readonly <<'SH'
set -eu
printf '%s\n' BoundingBox TriangleMesh MeshDiagnostics MeshRaycast Geometry/ConvexHull |
    xargs -P4 -I UNIT sh -c 'em++ @cad-bambu-flags.rsp -I/work/qhull-8.0.1/src -c "/upstream/src/libslic3r/$1.cpp" -o "${1##*/}.o"' sh UNIT
emcc -O2 $CAD_WASM_FLAGS -c /upstream/src/semver/semver.c -o semver.o
SH

FROM cad-fonts AS project-crypto
RUN --network=none mkdir openssl-wasm && tar -xzf openssl.tgz --strip-components=1 -C openssl-wasm && \
    cd openssl-wasm && CC=emcc AR=emar RANLIB=emranlib CFLAGS="$CAD_WASM_FLAGS" \
        perl Configure linux-generic32 no-asm no-shared no-dso no-tests no-afalgeng && \
    make -s -j6 build_generated && make -s -j6 libcrypto.a

FROM backup-geometry AS project-units
RUN --network=none --mount=from=inputs,source=/vendor,target=/upstream,readonly \
    --mount=from=inputs,source=/work/OCCT-7_6_0,target=/occt,readonly <<'SH'
set -eu
printf '%s\n' Format/AssemblyStepsJson Format/AssemblyTreeJson GCode/ThumbnailData MultiNozzleUtils NSVGUtils Preset |
    xargs -P4 -I UNIT sh -c 'em++ @cad-bambu-flags.rsp -c "/upstream/src/libslic3r/$1.cpp" -o "${1##*/}.o"' sh UNIT
SH

FROM inputs AS project-profiles
COPY --from=presets presets.py .
RUN --network=none mkdir source profiles && tar -xzf source.tgz -C source --strip-components=1 --wildcards \
        '*/resources/profiles/BBL*' '*/resources/info/*' '*/resources/flush/*' && \
    python3 -I presets.py source/resources profiles && \
    echo '6e3b324def45b6c13e01ab6b914b8e5b36b757873f525b45fee8976d1dd477a4  profiles/selected.sha256' | sha256sum -c -

FROM project-units AS backup-check
COPY --from=project-crypto /work/openssl-wasm/libcrypto.a /work/libcrypto.a
COPY --from=project-profiles /work/profiles/H3C /work/h3c
COPY backup.cpp project-settings.hpp verify-archives.py .
RUN --network=none --mount=from=inputs,source=/vendor,target=/upstream,readonly \
    --mount=from=inputs,source=/work/OCCT-7_6_0,target=/occt,readonly \
    em++ @cad-bambu-flags.rsp backup.cpp Model.o bbs_3mf.o ObjectID.o LocalesUtils.o miniz_extension.o miniz.o \
        Log.o LogSink.o utils.o Config.o PrintConfig.o Geometry.o Polygon.o Time.o PerfTrace.o \
        BoundingBox.o TriangleMesh.o MeshDiagnostics.o MeshRaycast.o ConvexHull.o semver.o \
        AssemblyStepsJson.o AssemblyTreeJson.o ThumbnailData.o MultiNozzleUtils.o NSVGUtils.o Preset.o \
        -Wl,--start-group /work/boost-step/stage/lib/libboost_*.a tbb-cad/clang*_32_release/libtbb.a \
        qhull-out/libqhullcpp.a qhull-out/libqhullstatic_r.a libcrypto.a -Wl,--end-group \
        -sENVIRONMENT=node -sPROXY_TO_PTHREAD=1 -sPTHREAD_POOL_SIZE=4 \
        -sEXIT_RUNTIME=1 -sINITIAL_MEMORY=134217728 --embed-file /work/h3c@/h3c -o backup.cjs && \
    mkdir /evidence && timeout 35 node backup.cjs > /evidence/backup.txt && \
    python3 -B verify-archives.py backup /work/object-backup.zip /work/box-project.3mf /work/h3c >> /evidence/backup.txt

FROM project-units AS contour-units
RUN --network=none --mount=from=inputs,source=/vendor,target=/upstream,readonly \
    --mount=from=inputs,source=/work/OCCT-7_6_0,target=/occt,readonly <<'SH'
set -eu
mkdir contour-units
set -- @cad-bambu-flags.rsp -I/upstream/src/clipper2/Clipper2Lib/include -I/work/qhull-8.0.1/src
# Preserve both stock Clipper implementations and their distinct namespaces.
printf '%s\n' libslic3r/AdaptiveLayerMerge libslic3r/Slicing libslic3r/TriangleMeshSlicer \
    libslic3r/ClipperUtils libslic3r/ExPolygon libslic3r/MultiPoint libslic3r/Polyline libslic3r/Point \
    libslic3r/clipper clipper/clipper clipper/clipper_z \
    clipper2/Clipper2Lib/src/clipper.engine clipper2/Clipper2Lib/src/clipper.offset \
    clipper2/Clipper2Lib/src/clipper.rectclip clipper2/Clipper2Lib/src/clipper2_z |
    xargs -P4 -I UNIT sh -c 'unit=$1; shift; em++ "$@" -c "/upstream/src/$unit.cpp" \
        -o "contour-units/$(printf %s "$unit" | tr / _).o"' sh UNIT "$@"
SH

FROM contour-units AS contour-check
COPY --from=project-profiles /work/profiles/H3C /work/h3c
COPY contour.cpp project-settings.hpp .
RUN --network=none --mount=from=inputs,source=/vendor,target=/upstream,readonly \
    --mount=from=inputs,source=/work/OCCT-7_6_0,target=/occt,readonly \
    em++ @cad-bambu-flags.rsp -I/upstream/src/clipper2/Clipper2Lib/include contour.cpp contour-units/*.o \
        Model.o ObjectID.o TriangleMesh.o MeshDiagnostics.o MeshRaycast.o ConvexHull.o BoundingBox.o \
        Config.o PrintConfig.o MultiNozzleUtils.o Geometry.o Polygon.o LocalesUtils.o semver.o \
        utils.o Log.o LogSink.o \
        -Wl,--start-group /work/boost-step/stage/lib/libboost_*.a tbb-cad/clang*_32_release/libtbb.a \
        qhull-out/libqhullcpp.a qhull-out/libqhullstatic_r.a -Wl,--end-group \
        -sENVIRONMENT=node -sPROXY_TO_PTHREAD=1 -sPTHREAD_POOL_SIZE=4 -sEXIT_RUNTIME=1 \
        -sINITIAL_MEMORY=134217728 --embed-file /work/h3c@/h3c -o contour.cjs && \
    mkdir /evidence && timeout 30 node contour.cjs > /evidence/contour.txt

FROM scratch AS contour-artifacts
COPY --from=contour-check /evidence/contour.txt /

FROM cad-fonts AS slice-math
ADD --checksum=sha256:705ae57ee2014b2c6fc0f572c85ee43276b99b6b256ee16c1a9d3a8c4e3609d5 \
    https://codeload.github.com/bambulab/gmp/tar.gz/refs/tags/6.2.1 /work/gmp.tgz
ADD --checksum=sha256:cf4f4b2d80abb79e820e78c8077b6725bbbb4e8f41896783c899087be0e94068 \
    https://www.mpfr.org/mpfr-3.1.6/mpfr-3.1.6.tar.bz2 /work/mpfr.tar.bz2
ADD --checksum=sha256:d7605e0a5a5ca17da7547592f6f6e4a59430a0bc861948974254d0de43eab4c0 \
    https://codeload.github.com/CGAL/cgal/zip/refs/tags/v5.4 /work/cgal.zip
# WASM uses the stock portable GMP implementation. Reuse the newer GNU
# config.sub from the pinned GMP tree so MPFR can recognize the target.
RUN --network=none mkdir gmp-src && tar -xzf gmp.tgz --strip-components=1 -C gmp-src && cd gmp-src && \
    CFLAGS="-O2 $CAD_WASM_FLAGS" CXXFLAGS="-O2 $CAD_WASM_FLAGS" CC_FOR_BUILD=gcc emconfigure ./configure \
        --host=wasm32-unknown-emscripten --disable-assembly --disable-shared \
        --enable-static --enable-cxx --prefix=/work/math-prefix && \
    emmake make -s -j6 && emmake make -s install
RUN --network=none tar -xjf mpfr.tar.bz2 && unzip -q cgal.zip && cd mpfr-3.1.6 && \
    cp /work/gmp-src/configfsf.sub config.sub && \
    CFLAGS="-O2 $CAD_WASM_FLAGS" emconfigure ./configure --host=wasm32-unknown-emscripten \
        --disable-shared --enable-static --with-gmp=/work/math-prefix --prefix=/work/math-prefix && \
    emmake make -s -j6 && emmake make -s install

FROM cad-fonts AS slice-png
ADD --checksum=sha256:c2856951bbf30e30861ace3765595d86ba13f2cf01279d901f6c62258c57f4ff \
    https://codeload.github.com/madler/zlib/zip/refs/tags/v1.2.13 /work/zlib.zip
ADD --checksum=sha256:3d22d46c566b1761a0e15ea397589b3a5f36ac09b7c785382e6470156c04247f \
    https://codeload.github.com/glennrp/libpng/zip/refs/tags/v1.6.35 /work/png.zip
RUN --network=none unzip -q zlib.zip && unzip -q png.zip && \
    emcmake cmake -S zlib-1.2.13 -B zlib-out -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
        -DCMAKE_BUILD_TYPE=Release -DCMAKE_C_FLAGS="$CAD_WASM_FLAGS" && \
    cmake --build zlib-out -j4 --target zlibstatic && \
    emcmake cmake -S libpng-1.6.35 -B png-out -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
        -DCMAKE_BUILD_TYPE=Release -DCMAKE_C_FLAGS="$CAD_WASM_FLAGS" -DPNG_SHARED=OFF -DPNG_STATIC=ON \
        -DPNG_TESTS=OFF "-DM_LIBRARY=$(emcc -print-file-name=libc.a)" -DPNG_PREFIX=prusaslicer_ \
        -DZLIB_LIBRARY=/work/zlib-out/libz.a '-DZLIB_INCLUDE_DIR=/work/zlib-1.2.13;/work/zlib-out' && \
    cmake --build png-out -j4 --target png_static

FROM cad-fonts AS slice-noise
ADD --checksum=sha256:7aae3433e4c841a1b15ddf40dc995b3d32efb154b92b6796888002e275bff859 \
    https://codeload.github.com/bambulab/libnoise/zip/refs/tags/v1.0.0 /work/libnoise.zip
RUN --network=none unzip -q libnoise.zip && \
    emcmake cmake -S libnoise-1.0.0 -B noise-out -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
        -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_FLAGS="$CAD_WASM_FLAGS" && \
    cmake --build noise-out -j4 --target libnoise_static

FROM contour-units AS slice-units
COPY --from=slice-png /work/libpng-1.6.35 /work/libpng-1.6.35
COPY --from=slice-png /work/png-out /work/png-out
COPY --from=slice-png /work/zlib-out/libz.a /work/libz.a
COPY --from=slice-math /work/math-prefix /work/math-prefix
COPY --from=slice-noise /work/libnoise-1.0.0/src /work/libnoise-1.0.0/src
COPY --from=slice-noise /work/noise-out/*.a /work/noise-lib/
COPY compile-slice.sh .
RUN --network=none --mount=from=inputs,source=/vendor,target=/upstream,readonly \
    --mount=from=inputs,source=/work/OCCT-7_6_0,target=/occt,readonly \
    --mount=from=slice-math,source=/work/cgal-5.4,target=/cgal,readonly \
    cmake --build tbb-cad -j4 --target tbbmalloc && \
    emcmake cmake -S /upstream/src/glu-libtess -B tess-out -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
        -DCMAKE_BUILD_TYPE=Release -DCMAKE_C_FLAGS="$CAD_WASM_FLAGS" && \
    cmake --build tess-out -j4 --target glu-libtess && sh compile-slice.sh

FROM project-profiles AS factory-resources
RUN --network=none cd /work/source/resources && mkdir /work/factory && \
    find profiles/BBL profiles/BBL.json flush info -type f \( -name '*.json' -o -name '*.txt' \) -print0 \
        | LC_ALL=C sort -z > /work/factory-files && \
    xargs -0 sha256sum < /work/factory-files > /work/factory.sha256 && \
    echo '391a7a5ab368d6cbc67da7e682b9ee128149866240d4511cb275530536cdacd5  /work/factory.sha256' | sha256sum -c - && \
    xargs -0 cp --parents --target-directory=/work/factory < /work/factory-files

FROM slice-units AS factory-units
RUN --network=none --mount=from=inputs,source=/vendor,target=/upstream,readonly \
    --mount=from=inputs,source=/work/OCCT-7_6_0,target=/occt,readonly <<'SH'
set -eu
printf '%s\n' PresetBundle NozzleInventory AppConfig |
    xargs -P3 -I UNIT sh -c 'em++ @cad-bambu-flags.rsp -c "/upstream/src/libslic3r/$1.cpp" -o "$1.o"' sh UNIT
SH

FROM factory-units AS slice-link
COPY --from=project-crypto /work/openssl-wasm/libcrypto.a /work/libcrypto.a
COPY --from=factory-resources /work/factory /work/factory
COPY slice.cpp factory-settings.hpp thread-platform.cpp slice-runtime.mjs .
RUN --network=none printf '%s\n' @cad-bambu-flags.rsp -I/upstream/src/clipper2/Clipper2Lib/include \
    slice.cpp thread-platform.cpp ./*.o contour-units/*.o slice-units/*.o \
    -Wl,--wrap=pthread_setname_np,--wrap=pthread_getname_np \
    -Wl,--start-group /work/boost-step/stage/lib/libboost_*.a tbb-cad/clang*_32_release/libtbb*.a \
    qhull-out/libqhullcpp.a qhull-out/libqhullstatic_r.a libcrypto.a png-out/libpng16.a libz.a \
    tess-out/libglu-libtess.a math-prefix/lib/libmpfr.a math-prefix/lib/libgmpxx.a math-prefix/lib/libgmp.a \
    noise-lib/*.a -Wl,--end-group \
    -sMODULARIZE=1 -sEXPORT_ES6=1 -sPROXY_TO_PTHREAD=1 -sPTHREAD_POOL_SIZE=5 -sEXIT_RUNTIME=1 \
    -sINITIAL_MEMORY=268435456 -sEXPORTED_RUNTIME_METHODS=FS,callMain --embed-file /work/factory@/factory \
    > slice-link.rsp

FROM slice-link AS slice-check
COPY --from=project-profiles /work/profiles/H3C /work/h3c
COPY slice-node.mjs verify-archives.py .
RUN --network=none --mount=from=inputs,source=/vendor,target=/upstream,readonly \
    --mount=from=inputs,source=/work/OCCT-7_6_0,target=/occt,readonly \
    em++ @slice-link.rsp -sENVIRONMENT=node -o slice.mjs && \
    mkdir /evidence && timeout 45 node slice-node.mjs > /evidence/slice.txt && \
    python3 -B verify-archives.py slice /work/h3c.3mf /work/h3c.gcode /work/h3c >> /evidence/slice.txt

FROM scratch AS slice-artifacts
COPY --from=slice-check /evidence/slice.txt /

FROM slice-link AS slice-browser-link
RUN --network=none --mount=from=inputs,source=/vendor,target=/upstream,readonly \
    --mount=from=inputs,source=/work/OCCT-7_6_0,target=/occt,readonly \
    em++ @slice-link.rsp -sENVIRONMENT=web,worker -o slice.mjs

FROM scratch AS slice-browser-artifacts
COPY --from=slice-browser-link /work/slice.mjs /work/slice.wasm /work/slice-runtime.mjs /
COPY --from=project-profiles /work/profiles/H3C /h3c
COPY --from=project-profiles /work/profiles/profiles.json /profiles.json

FROM scratch AS cad-artifacts
COPY --from=cad-check /evidence/cad.txt /
COPY --from=step-check /evidence/step.txt /
COPY --from=backup-check /evidence/backup.txt /

FROM scratch AS artifacts
COPY --from=archive-deps /evidence/ /
COPY --from=thread-check /evidence/thread.txt /
