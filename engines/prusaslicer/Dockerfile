FROM debian@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979 AS tools
# Only acquire from a signed, pinned trixie package index.
RUN test "$(dpkg --print-architecture)" = arm64 && \
    rm /etc/apt/sources.list.d/debian.sources && \
    echo 'deb http://deb.debian.org/debian trixie main' > /etc/apt/sources.list && \
    echo 'deb [check-valid-until=no] http://snapshot.debian.org/archive/debian-security/20261228T000000Z trixie-security main' >> /etc/apt/sources.list && \
    apt-get update && \
    echo 'bfacad4ca61899ce20d4a0d439f29339f66541561b67506364efb88e27dee870  /var/lib/apt/lists/deb.debian.org_debian_dists_trixie_InRelease' | sha256sum -c - && \
    echo '099cd533bd045ec9ded66f0c7371abaddc999ead1e2def018af6a7a4622c9867  /var/lib/apt/lists/snapshot.debian.org_archive_debian-security_20261228T000000Z_dists_trixie-security_InRelease' | sha256sum -c - && \
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    clang cmake ninja-build patch unzip xz-utils pkg-config g++ \
    libboost-log-dev libboost-locale-dev libboost-nowide-dev libboost-iostreams-dev \
    libcereal-dev libcgal-dev libcurl4-gnutls-dev libdbus-1-dev libeigen3-dev \
    libglew-dev libnlopt-cxx-dev libpng-dev libjpeg-dev libqhull-dev \
    libopenvdb-dev libtbb-dev libz3-dev libexpat1-dev nlohmann-json3-dev zlib1g-dev && \
    dpkg-query -W > /toolchain.tsv
ENV CC=clang CXX=clang++

FROM tools AS configured
WORKDIR /src
COPY source.tgz packaging.tar.xz heatshrink.zip bgcode.zip nanosvg.zip inputs.sha256 output.patch ./
RUN --network=none sha256sum -c inputs.sha256 && \
    tar xzf source.tgz --strip-components=1 && \
    echo 'a6155d92471d3b0ae11bed051bb04a4c1157fd6b05fef22416eafd12bce9c839  resources/profiles/PrusaResearch.ini' | sha256sum -c - && \
    tar xf packaging.tar.xz && \
    patch -p1 --batch --fuzz=0 < debian/patches/compatibility-with-CGAL-6.0-and-5.6.x.patch && \
    patch -p1 --batch --fuzz=0 < debian/patches/Workaround-missing-Z3-cmake-files.patch && \
    patch -p1 --batch --fuzz=0 < output.patch && \
    unzip -q nanosvg.zip && cp -r nanosvg-*/src /usr/local/include/nanosvg
RUN --network=none unzip -q heatshrink.zip && \
    cp deps/+heatshrink/CMakeLists.txt deps/+heatshrink/Config.cmake.in heatshrink-0.4.1/ && \
    cmake -G Ninja -S heatshrink-0.4.1 -B /heat -DCMAKE_BUILD_TYPE=Release && \
    cmake --build /heat -j2 --target install && \
    unzip -q bgcode.zip && \
    cmake -G Ninja -S libbgcode-* -B /bg -DCMAKE_BUILD_TYPE=Release \
        -DLibBGCode_BUILD_TESTS=OFF -DLibBGCode_BUILD_CMD_TOOL=OFF && \
    cmake --build /bg -j2 --target install
RUN --network=none cmake -G Ninja -B /build -DSLIC3R_GUI=OFF -DSLIC3R_BUILD_TESTS=OFF \
        -DSLIC3R_ENABLE_FORMAT_STEP=OFF -DSLIC3R_DESKTOP_INTEGRATION=OFF -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_CXX_FLAGS_RELEASE="-O0 -g0 -DNDEBUG -ffunction-sections -fdata-sections" \
        -DOPENVDB_FIND_MODULE_PATH=/usr/lib/aarch64-linux-gnu/cmake/OpenVDB

FROM configured AS core
RUN --network=none cmake --build /build -j2 --target libslic3r

FROM core AS adapter
COPY families/slic3r/*.hpp /port/families/slic3r/
COPY *.hpp check.cpp /port/
RUN --network=none printf '%s\n' \
        'add_executable(prusa-check /port/check.cpp)' \
        'target_include_directories(prusa-check PRIVATE /port)' \
        'target_link_libraries(prusa-check PRIVATE libslic3r TBB::tbb)' \
        'target_link_options(prusa-check PRIVATE -Wl,--gc-sections)' >> CMakeLists.txt && \
    cmake --build /build -j2 --target prusa-check
# Stage only the test executable, one verified catalog and its runtime.
RUN --network=none mkdir -p /runtime/usr/lib/aarch64-linux-gnu /runtime/profiles && \
    cp resources/profiles/PrusaResearch.ini /runtime/profiles && \
    cp /build/prusa-check /toolchain.tsv /runtime && \
    /lib/ld-linux-aarch64.so.1 --list /build/prusa-check > /closure && \
    ! grep -Ei 'wx_|libgtk|libcurl|libusb|libhidapi|not found' /closure && \
    awk '$2 == "=>" {print $3}' /closure | xargs cp -L -t /runtime/usr/lib/aarch64-linux-gnu && \
    cd /runtime && sha256sum prusa-check profiles/PrusaResearch.ini toolchain.tsv usr/lib/aarch64-linux-gnu/* > build.sha256

FROM adapter AS config-observer
COPY candidate.sha256 /
RUN --network=none cd /runtime && sha256sum -c /candidate.sha256 && \
    sha256sum --quiet -c build.sha256 && \
    sha256sum prusa-check build.sha256 toolchain.tsv profiles/PrusaResearch.ini /src/source.tgz
COPY config/ /port/config/
RUN --network=none printf '%s\n' \
        'add_executable(config-reference /port/config/observer.cpp)' \
        'target_include_directories(config-reference PRIVATE /port)' \
        'target_link_libraries(config-reference PRIVATE libslic3r TBB::tbb)' \
        'target_link_options(config-reference PRIVATE -Wl,--gc-sections)' >> CMakeLists.txt && \
    cmake --build /build -j1 --target config-reference && \
    cd /build && wc -c config-reference && sha256sum config-reference > proposed.sha256

FROM scratch AS config-digest
COPY --from=config-observer /build/proposed.sha256 /

FROM debian@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979 AS native-runtime
COPY --from=adapter /runtime/ /
COPY candidate.sha256 /
USER 65534:65534

FROM native-runtime AS config-replay
COPY --from=config-observer /build/config-reference /
COPY config-reference.sha256 run.sh /
CMD ["sh", "/run.sh"]

FROM native-runtime AS native
CMD ["sh", "-ec", "sha256sum prusa-check build.sha256 toolchain.tsv && sha256sum -c candidate.sha256 && sha256sum --quiet -c build.sha256 && timeout 360 /prusa-check && sha256sum /tmp/*.gcode /tmp/*.bgcode"]
