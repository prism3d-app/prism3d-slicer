# syntax=docker/dockerfile:1@sha256:572cebbc2b15e6f84c077742952674889cb63cd5e9b80abdffcbe587b6f19183
FROM debian:trixie-slim@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979 AS tools
ARG BUILDPLATFORM
ARG TARGETPLATFORM
ARG TARGETARCH
COPY snapshot.sources /etc/apt/sources.list.d/debian.sources
RUN test "$BUILDPLATFORM" = "$TARGETPLATFORM" && test "$(dpkg --print-architecture)" = "$TARGETARCH" && \
    apt-get update --error-on=any && \
    apt-get install -y --no-install-recommends \
      clang cmake g++ ninja-build pkg-config unzip python3 \
      libboost-log-dev libboost-locale-dev libboost-nowide-dev libboost-iostreams-dev \
      libcereal-dev libcurl4-gnutls-dev libdbus-1-dev libeigen3-dev \
      libglew-dev libnlopt-cxx-dev libpng-dev libjpeg-dev libqhull-dev libgmp-dev libmpfr-dev \
      libopenvdb-dev libtbb-dev libz3-dev libexpat1-dev nlohmann-json3-dev zlib1g-dev && \
    dpkg-query -W > /toolchain.tsv && rm -rf /var/lib/apt/lists/*
ENV CC=clang CXX=clang++

FROM tools AS source
WORKDIR /inputs
COPY *.tgz *.zip archives.sha256 ./
RUN --network=none sha256sum -c archives.sha256 && \
    mkdir upstream && tar xzf source.tgz --strip-components=1 -C upstream && \
    printf '%s  %s\n' a6155d92471d3b0ae11bed051bb04a4c1157fd6b05fef22416eafd12bce9c839 \
      upstream/resources/profiles/PrusaResearch.ini | sha256sum -c - && \
    unzip -q nanosvg.zip && cp -r nanosvg-*/src /usr/local/include/nanosvg && unzip -q cgal.zip

FROM source AS dependencies
RUN --network=none unzip -q heatshrink.zip && \
    cp upstream/deps/+heatshrink/CMakeLists.txt upstream/deps/+heatshrink/Config.cmake.in heatshrink-0.4.1/ && \
    cmake -G Ninja -S heatshrink-0.4.1 -B /heat -DCMAKE_BUILD_TYPE=Release && \
    cmake --build /heat -j2 --target install && \
    unzip -q bgcode.zip && \
    cmake -G Ninja -S libbgcode-* -B /bg -DCMAKE_BUILD_TYPE=Release -DLibBGCode_BUILD_TESTS=OFF \
      -DLibBGCode_BUILD_CMD_TOOL=ON && cmake --build /bg -j2 --target install
# Match the upstream CMake target name with Debian's pkg-config metadata.
# This changes dependency discovery, not the native compiler sources.
RUN --network=none mkdir /z3 && printf '%s\n' \
    'find_package(PkgConfig REQUIRED)' \
    'pkg_check_modules(Z3 REQUIRED IMPORTED_TARGET z3)' \
    'add_library(z3::libz3 ALIAS PkgConfig::Z3)' > /z3/Z3Config.cmake

FROM dependencies AS core
RUN --network=none --mount=from=source,source=/inputs/upstream,target=/upstream,readonly \
    cmake -G Ninja -S /upstream -B /build -DSLIC3R_GUI=OFF -DSLIC3R_BUILD_TESTS=OFF \
      -DSLIC3R_ENABLE_FORMAT_STEP=OFF -DSLIC3R_DESKTOP_INTEGRATION=OFF -DCMAKE_BUILD_TYPE=Release \
      -DCMAKE_CXX_FLAGS_RELEASE="-O1 -g0 -DNDEBUG" -DZ3_DIR=/z3 \
      -DCGAL_DIR=/inputs/cgal-5.6.2 -DOPENVDB_FIND_MODULE_PATH="/usr/lib/$(gcc -print-multiarch)/cmake/OpenVDB" && \
    cmake --build /build -j4 --target PrusaSlicer && \
    install -D -m 0555 /build/src/prusa-slicer /reference/bin/prusa-slicer

FROM tools
COPY --from=core /reference /reference
COPY --from=dependencies /usr/local/ /usr/local/
COPY --from=source /inputs/upstream/resources/ /reference/resources/
COPY --chmod=0444 box.stl /reference/box.stl
COPY --chmod=0444 capture.py /capture.py
WORKDIR /reference
USER 65534:65534
ENTRYPOINT ["/usr/bin/env", "-i", "PATH=/usr/bin:/bin", "LC_ALL=C", "/usr/bin/timeout", "-k", "5", "90", "python3", "-IB", "/capture.py"]
