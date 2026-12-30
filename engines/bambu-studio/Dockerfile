# Local comparison only. Build the lifecycle binding separately from the vendor ELF.
FROM gcc@sha256:a689e29bc3adf4663ef9a141d23081252764d1319c63f591a027bd6fd676f4c1 AS binding
WORKDIR /src
COPY --from=family adapter.hpp bounded_output.hpp conformance.hpp ./
COPY binding.cpp ./
RUN --network=none g++ -std=c++17 -O2 -Wall -Wextra -Werror -pedantic \
    -static-libstdc++ -static-libgcc binding.cpp -o /binding

# Same signed Ubuntu snapshot as the Centauri reference. No plugin installation or AppRun.
FROM ubuntu@sha256:2cdbdced2e493da98397988c0b9d4da21e8d4e4294a9bda51ee17d2df95e246a AS reference
ADD --checksum=sha256:641de77d8f142cfd62a1a6f964ba67b20754d3337c480efb529d086075a06c9a https://snapshot.ubuntu.com/ubuntu/20261220T000000Z/pool/main/c/ca-certificates/ca-certificates_20240203_all.deb /ca.deb
RUN dpkg-deb -x /ca.deb /certs && \
    cat /certs/usr/share/ca-certificates/mozilla/*.crt > /etc/ssl-certs.crt && \
    rm /etc/apt/sources.list.d/ubuntu.sources && \
    echo 'deb https://snapshot.ubuntu.com/ubuntu/20261220T000000Z/ noble main universe' > /etc/apt/sources.list && \
    echo 'deb https://snapshot.ubuntu.com/ubuntu/20261220T000000Z/ noble-updates main universe' >> /etc/apt/sources.list && \
    echo 'Acquire::https::CaInfo "/etc/ssl-certs.crt";' > /etc/apt/apt.conf.d/99cert && \
    apt-get update -o APT::Update::Error-Mode=any && \
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        squashfs-tools binutils libwebkit2gtk-4.1-0 libglu1-mesa libsm6 libwayland-egl1 \
        libsecret-1-0 libopengl0 libegl1 python3
RUN --network=none --mount=type=bind,source=b.AppImage,target=/input \
    echo '7a94fed5e851157dd6ec18877a7657dd6d6407284c592736d3144555ed5bc04c  /input' | sha256sum -c - && \
    unsquashfs -processors 2 -o 944632 -d /app /input bin resources/profiles/BBL resources/profiles/BBL.json resources/flush resources/info && \
    chmod -R a+rX /app && \
    echo 'd9d073091031c82201561d8a1cae0d834817239fc31f2cf36131b12e2495d02f  /app/bin/bambu-studio' | sha256sum -c -
COPY presets.py /
RUN --network=none --mount=type=bind,source=source.tgz,target=/input \
    echo '0b867d2ea5efdc0a832274a4c3942d1200368aab7726def09d48b9f1d71f9e8c  /input' | sha256sum -c - && \
    mkdir /source /in && tar xzf /input -C /source --strip-components=1 --wildcards \
        '*/resources/profiles/BBL*' '*/resources/info/*' '*/resources/flush/*' '*/LICENSE' && \
    echo '57c8ff33c9c0cfc3ef00e650a1cc910d7ee479a8bc509f6c9209a7c2a11399d6  /source/LICENSE' | sha256sum -c - && \
    python3 -I /presets.py /source/resources /in && \
    echo '6e3b324def45b6c13e01ab6b914b8e5b36b757873f525b45fee8976d1dd477a4  /in/selected.sha256' | sha256sum -c - && \
    cd /app/resources && sha256sum -c /in/selected.sha256 && \
    find profiles/BBL profiles/BBL.json flush info -type f \( -name '*.json' -o -name '*.txt' \) -print0 \
        | LC_ALL=C sort -z | xargs -0 sha256sum > /in/catalog.sha256 && \
    echo '391a7a5ab368d6cbc67da7e682b9ee128149866240d4511cb275530536cdacd5  /in/catalog.sha256' | sha256sum -c - && \
    mkdir profiles/BBL/machine_full profiles/BBL/process_full && \
    cp 'profiles/BBL/machine/Bambu Lab H3C.json' 'profiles/BBL/machine/Bambu Lab P1S.json' profiles/BBL/machine_full/ && \
    cp /in/P1S/machine.json 'profiles/BBL/machine_full/Bambu Lab P1S 0.4 nozzle.json' && \
    cp /in/P1S/process.json 'profiles/BBL/process_full/0.20mm Standard @BBL X1C.json' && rm -r /source
USER 65534:65534
ENV LC_ALL=C HOME=/tmp
RUN --network=none dpkg-query -W > /tmp/packages && \
    echo 'b5c34449ae584d03e44986385bb97e3e19820d8f45278b38db78ae3648725c4a  /tmp/packages' | sha256sum -c - && \
    LD_LIBRARY_PATH=/app/bin /lib64/ld-linux-x86-64.so.2 --list /app/bin/bambu-studio > /tmp/list && \
    awk '/ => / {print $3} /ld-linux/ {print $1}' /tmp/list | sort | xargs sha256sum > /tmp/libs && \
    echo '1b145e318021545750ace8be4f6b314a57111b157096aa9451d4f947967ef4f0  /tmp/libs' | sha256sum -c -
COPY --from=binding /binding /
COPY release.py evidence.py /
WORKDIR /tmp

# Reuse the verified release unchanged; compare both input sets independently.
FROM reference AS comparison
COPY factory.json core/compare.py /
RUN --network=none echo '9a8fc25c8a37c02519ef50e742b2619f43cda20ad6a6da96f2f2b727cdee8003  /factory.json' | sha256sum -c -

FROM comparison AS factory
USER root
RUN --network=none python3 -B /compare.py && \
    cp /in/P1S/machine.json '/app/resources/profiles/BBL/machine_full/Bambu Lab P1S 0.4 nozzle.json' && \
    cp /in/P1S/process.json '/app/resources/profiles/BBL/process_full/0.20mm Standard @BBL X1C.json' && \
    sha256sum /in/profiles.json
USER 65534:65534
