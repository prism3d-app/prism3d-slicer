FROM debian@sha256:898b9f95fe67a02cfcc6bf94ad4876c4294e434edc9052e858cb430c2af40ec5 AS compiler
ADD --checksum=sha256:0d5f444f594e48c1e16a41d8fc628a09b24c658916a1274025c2330f2a802bed https://snapshot.debian.org/archive/debian/20261220T000000Z/pool/main/c/ca-certificates/ca-certificates_20230311%2Bdeb12u1_all.deb /ca.deb
RUN dpkg-deb -x /ca.deb /certs && \
    cat /certs/usr/share/ca-certificates/mozilla/*.crt > /etc/ssl-certs.crt && \
    rm /etc/apt/sources.list.d/debian.sources && \
    echo 'deb https://snapshot.debian.org/archive/debian/20261220T000000Z/ bookworm main' > /etc/apt/sources.list && \
    echo 'deb [check-valid-until=no] https://snapshot.debian.org/archive/debian-security/20261220T000000Z/ bookworm-security main' >> /etc/apt/sources.list && \
    echo 'Acquire::https::CaInfo "/etc/ssl-certs.crt";' > /etc/apt/apt.conf.d/99cert && \
    apt-get update -o APT::Update::Error-Mode=any && \
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        g++ cmake ninja-build libboost-log1.81-dev libboost-locale1.81-dev \
        libboost-nowide1.81-dev libeigen3-dev libcereal-dev libtbb-dev python3
RUN apt-get install -y --no-install-recommends libssl-dev libjpeg-dev
RUN --network=none dpkg-query -W > /packages && \
    echo '24f67accbe2b4788ebcaa3e6005dd1239d94d4529c3aa99d88f153aa610b4d9d  /packages' | sha256sum -c -

# Source-only partial link. No release runtime, GUI sources or factory executable.
FROM compiler AS print-build
RUN --network=none --mount=type=bind,source=source.tar.gz,target=/src.tgz \
    echo '1a2786f66c7f52bc651a1a6151934905548e16f4d6fc976530fee29ad28c1163  /src.tgz' > /source.sha256 && \
    sha256sum -c /source.sha256 && \
    mkdir /vendor && tar -C /vendor -xzf /src.tgz --strip-components=1 --wildcards \
        '*/src/libslic3r/*' '*/version.inc' '*/deps_src/admesh/*' '*/deps_src/clipper*' \
        '*/deps_src/ankerl/*' '*/deps_src/expat/*.h' '*/deps_src/fast_float/*' \
        '*/deps_src/miniz/*' '*/deps_src/nlohmann/*' '*/deps_src/nanosvg/*.h' \
        '*/deps_src/semver/*' '*/deps_src/Shiny/*.h' '*/deps_src/libigl/igl/Hit.h' \
        '*/deps_src/qhull/src/*' '*/deps_src/libnest2d/tools/benchmark.h' \
        '*/resources/profiles/Elegoo*.json' && \
    cd /vendor/resources/profiles && \
    find Elegoo -name '*.json' -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum > /catalog && \
    echo '63bb7271dc594bafa8d1d933ded8cf2f1e5d384c039c5d9c1198ed31654a44af  /catalog' | sha256sum -c -
COPY print/ /print/
COPY fixtures.py ECC.json /print/
USER 65534:65534
ENV LC_ALL=C HOME=/tmp
WORKDIR /tmp

FROM compiler AS factory
# Match the archive from the manufacturer's deps/CGAL/CGAL.cmake.
RUN apt-get install -y --no-install-recommends libgmp-dev libmpfr-dev
RUN --network=none dpkg-query -W > /packages && \
    echo '92880a02c570bde9566683083f2dda16e7a1142d69becb63d081ff7486576c57  /packages' | sha256sum -c -
ADD --checksum=sha256:5d577acb4a9918ccb960491482da7a3838f8d363aff47e14d703f19fd84733d4 https://github.com/CGAL/cgal/releases/download/v5.6.3/CGAL-5.6.3.zip /cgal.zip
RUN --network=none cmake -E tar xf /cgal.zip CGAL-5.6.3/include
RUN --network=none --mount=type=bind,source=source.tar.gz,target=/src.tgz \
    echo '1a2786f66c7f52bc651a1a6151934905548e16f4d6fc976530fee29ad28c1163  /src.tgz' | sha256sum -c - && \
    mkdir /vendor && tar -C /vendor -xzf /src.tgz --strip-components=1 --wildcards \
        '*/src/libslic3r/*' '*/deps_src/*' '*/resources/profiles/Elegoo*' '*/version.inc' \
        '*/src/slic3r/Utils/ColorSpaceConvert.*' '*/src/slic3r/GUI/Plater.cpp' '*/resources/flush/*'
COPY CMakeLists.txt probe.cpp build.sh geometry.cpp geometry.cmake fixtures.py ECC.json ECC2.json /probe/
COPY paths.cmake paths.cpp paths.hpp /probe/
USER 65534:65534
ENV LC_ALL=C HOME=/tmp
WORKDIR /tmp
