FROM debian@sha256:898b9f95fe67a02cfcc6bf94ad4876c4294e434edc9052e858cb430c2af40ec5 AS vendor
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
RUN --network=none --mount=type=bind,source=snap.tgz,target=/src.tgz \
    echo '0b7d4c3a41cf9f9b93fc65bcb4caca6fe9342d7b183bad6a53e1aae954a68432  /src.tgz' | sha256sum -c - && \
    mkdir /vendor && tar -C /vendor -xzf /src.tgz --strip-components=1 --wildcards \
        '*/src/libslic3r/*' '*/deps_src/*' '*/src/common_func/common_func.hpp' '*/resources/info/*'
RUN --network=none --mount=type=bind,source=profiles.tgz,target=/profiles.tgz \
    echo 'ec5597627430561843e74b7163c57d5c87ee4c59121f41e78123db68afafc562  /profiles.tgz' | sha256sum -c - && \
    mkdir /vendor/resources/profiles && tar -C /vendor/resources/profiles -xzf /profiles.tgz \
        --strip-components=1 --wildcards '*/Snapmaker.json' '*/Snapmaker/*' && \
    cd /vendor/resources/profiles && LC_ALL=C && export LC_ALL && \
    find Snapmaker -type f -name '*.json' -print0 > /paths && sort -z /paths > /sorted && \
    xargs -0 sha256sum < /sorted > /catalog && \
    echo 'cd536d02083360fd019134ab18bb9c93bd78e1c23633ca8a1c3f47656a1e66bc  /catalog' | sha256sum -c -
FROM vendor AS pipeline
RUN apt-get install -y --no-install-recommends clang-14 lld-14 libocct-data-exchange-dev \
        libmpfr-dev libnoise-dev libqhull-dev libnlopt-cxx-dev libpng-dev libexpat1-dev \
        libboost-iostreams1.81-dev && \
    apt-get download libcgal-dev && dpkg-deb -x libcgal-dev*.deb /cgal
COPY in/original.stl moved.stl /in/
RUN --network=none dpkg-query -W > /inventory && sha256sum -c <<'EOF'
7cf9814dd4f31ae0d519752bfd5ec361802f9c53a0a8cdfc393df3f277b3cec1  /inventory
d1839ff1be793d666b8683d61b7edd9093861bb1d9a3e59ea6ee924fe9e52d2a  /libcgal-dev_5.5.1-2_arm64.deb
6492ede3e3540b7cbcb50d44c4c332e7249fdb2dd914b11ed0361eb61c433cd3  /in/original.stl
e29c854f4635a1cbbf0d3ff630d7562cd2f7919977bb9ffb4113cd2d36cf2437  /in/moved.stl
EOF
COPY CMakeLists.txt probe.cpp slice.cpp build.sh /probe/
USER 65534:65534
ENV LC_ALL=C HOME=/tmp CC=clang-14 CXX=clang++-14
WORKDIR /tmp

FROM vendor AS factory
COPY CMakeLists.txt probe.cpp build.sh /probe/
USER 65534:65534
ENV LC_ALL=C HOME=/tmp
WORKDIR /tmp
