FROM debian@sha256:898b9f95fe67a02cfcc6bf94ad4876c4294e434edc9052e858cb430c2af40ec5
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
RUN apt-get install -y --no-install-recommends libexpat1-dev libpng-dev libnoise-dev
RUN --network=none dpkg-query -W > /packages && \
    echo 'c11fb915843e8d42ba1c773dcd3baa976bd5748e960eff85b3413b5f98f6b6f9  /packages' | sha256sum -c -
RUN apt-get install -y --no-install-recommends clang-14 lld-14 libmpfr-dev libnlopt-cxx-dev libboost-iostreams1.81-dev && \
    apt-get download libcgal-dev && dpkg-deb -x libcgal-dev*.deb /cgal
RUN --network=none dpkg-query -W > /inventory && sha256sum -c <<'EOF'
4eccf76fe6f48775382c6d32fe196ef1bbe4ac77bbd4d5532681897166c9c43a  /inventory
d1839ff1be793d666b8683d61b7edd9093861bb1d9a3e59ea6ee924fe9e52d2a  /libcgal-dev_5.5.1-2_arm64.deb
EOF
RUN --network=none --mount=type=bind,source=source.tgz,target=/input \
    echo '0b867d2ea5efdc0a832274a4c3942d1200368aab7726def09d48b9f1d71f9e8c  /input' | sha256sum -c - && \
    mkdir /vendor && tar -C /vendor -xzf /input --strip-components=1 --wildcards \
        '*/src/libslic3r/*' '*/src/semver/*' '*/src/clipper*' '*/src/miniz/*' \
        '*/src/nlohmann/*' '*/src/fast_float/*' '*/src/ankerl/*' '*/src/eigen/*' \
        '*/src/admesh/*' '*/src/qhull/*' '*/src/boost/nowide/cenv.hpp' '*/src/libigl/igl/Hit.h' '*/src/nanosvg/*.h' \
        '*/src/libnest2d/tools/*' '*/src/libnest2d/include/*' '*/src/Shiny/*.h' \
        '*/src/agg/*' '*/src/glu-libtess/*' \
        '*/src/slic3r/GUI/Plater.cpp' '*/src/slic3r/Utils/ColorSpaceConvert.*' \
        '*/resources/profiles/BBL*' '*/resources/info/*' '*/resources/flush/*' '*/version.inc' '*/LICENSE' && \
    echo '57c8ff33c9c0cfc3ef00e650a1cc910d7ee479a8bc509f6c9209a7c2a11399d6  /vendor/LICENSE' | sha256sum -c -
RUN --network=none cd /vendor/resources && \
    find profiles/BBL profiles/BBL.json flush info -type f \( -name '*.json' -o -name '*.txt' \) -print0 \
        | LC_ALL=C sort -z | xargs -0 sha256sum > /catalog.sha256 && \
    echo '391a7a5ab368d6cbc67da7e682b9ee128149866240d4511cb275530536cdacd5  /catalog.sha256' | sha256sum -c -
COPY core/*.cpp core/CMakeLists.txt core/observer.hpp core/observer.cmake /core/
COPY core/compare.py core/verify.py core/transition.py evidence.py /core/
USER 65534:65534
ENV LC_ALL=C HOME=/tmp CC=clang-14 CXX=clang++-14
WORKDIR /tmp
