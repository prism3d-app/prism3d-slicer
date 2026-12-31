FROM debian@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979 AS tools
ARG BUILDPLATFORM
ARG TARGETPLATFORM
ARG TARGETARCH
RUN test "$BUILDPLATFORM" = "$TARGETPLATFORM" && test "$(dpkg --print-architecture)" = "$TARGETARCH" && \
    rm /etc/apt/sources.list.d/debian.sources && \
    echo 'deb http://deb.debian.org/debian trixie main' > /etc/apt/sources.list && \
    echo 'deb [check-valid-until=no] http://snapshot.debian.org/archive/debian-security/20261228T000000Z trixie-security main' >> /etc/apt/sources.list && \
    apt-get update -o APT::Update::Error-Mode=any && \
    echo 'bfacad4ca61899ce20d4a0d439f29339f66541561b67506364efb88e27dee870  /var/lib/apt/lists/deb.debian.org_debian_dists_trixie_InRelease' | sha256sum -c - && \
    echo '099cd533bd045ec9ded66f0c7371abaddc999ead1e2def018af6a7a4622c9867  /var/lib/apt/lists/snapshot.debian.org_archive_debian-security_20261228T000000Z_dists_trixie-security_InRelease' | sha256sum -c - && \
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        g++ binutils cmake make unzip libboost-dev libcereal-dev libeigen3-dev libtbb-dev zlib1g-dev && \
    dpkg-query -W > /toolchain.tsv
RUN --network=none case "$TARGETARCH:$(uname -m):$(g++ -dumpmachine)" in \
    amd64:x86_64:x86_64-linux-gnu|arm64:aarch64:aarch64-linux-gnu) ;; *) exit 1 ;; esac

FROM tools AS source
WORKDIR /inputs
COPY source.tgz heatshrink.zip bgcode.zip nanosvg.zip archives.sha256 ./
RUN --network=none sha256sum -c archives.sha256 && \
    mkdir upstream && tar xzf source.tgz --strip-components=1 -C upstream && \
    sha256sum source.tgz > /inputs.sha256 && \
    cd upstream && sha256sum resources/profiles/PrusaResearch.ini >> /inputs.sha256
# Generate the upstream version header out of tree. Only the dependency
# projects need configuration; do not patch CGAL or Z3 into PrusaSlicer.
RUN --network=none printf '%s\n' 'include(upstream/version.inc)' \
        'configure_file(upstream/src/libslic3r/libslic3r_version.h.in generated/libslic3r_version.h @ONLY)' \
        > version.cmake && cmake -P version.cmake && \
    unzip -q nanosvg.zip && cp -r nanosvg-*/src generated/nanosvg && \
    unzip -q heatshrink.zip && \
    cp upstream/deps/+heatshrink/CMakeLists.txt upstream/deps/+heatshrink/Config.cmake.in heatshrink-0.4.1/ && \
    cmake -S heatshrink-0.4.1 -B /heat && cmake --build /heat -j2 --target install && \
    unzip -q bgcode.zip && cmake -S libbgcode-* -B bg -DLibBGCode_BUILD_TESTS=OFF \
        -DLibBGCode_BUILD_CMD_TOOL=OFF -DLibBGCode_BUILD_COMPONENT_Convert=OFF
COPY compile.sh .

# Both compilers see the same read-only upstream tree. No adapter, custom
# scheduler, generated kernel source or patched headers in either build.
FROM tools AS native
WORKDIR /build
RUN --network=none --mount=from=source,source=/inputs,target=/inputs \
    sh /inputs/compile.sh native && \
    cd / && sha256sum toolchain.tsv > native.sha256 && \
    cd /build && sha256sum upstream-native.o >> /native.sha256

FROM emscripten/emsdk@sha256:ee03ae8611b1f71584b8419bb0edcecbde7c1003a6d45269049bbb51df1227bd AS sdk-arm64
FROM emscripten/emsdk@sha256:d4d9b9a07e28f8795ebca83b4b3bf98febb65f956e1364ac32483eea3d99bd8f AS sdk-amd64
FROM sdk-${TARGETARCH} AS wasm
ARG BUILDPLATFORM
ARG TARGETPLATFORM
ARG TARGETARCH
WORKDIR /build
RUN --network=none test "$BUILDPLATFORM" = "$TARGETPLATFORM" && \
    test "$(dpkg --print-architecture)" = "$TARGETARCH" && \
    test "$(em++ -dumpversion)" = 6.0.10 && test "$(em++ -dumpmachine)" = wasm32-unknown-emscripten
COPY --from=tools /usr/include/boost include/boost/
COPY --from=tools /usr/include/cereal include/cereal/
COPY --from=tools /usr/include/eigen3/Eigen include/eigen3/Eigen/
COPY --from=tools /usr/include/oneapi include/oneapi/
COPY --from=tools /usr/include/tbb include/tbb/
RUN --network=none --mount=from=source,source=/inputs,target=/inputs \
    PATH="/emsdk/upstream/bin:$PATH" sh /inputs/compile.sh wasm && sha256sum upstream-wasm.o > /wasm.sha256

FROM scratch AS upstream-identities
COPY --from=source /inputs.sha256 /
COPY --from=native /native.sha256 /
COPY --from=wasm /wasm.sha256 /
