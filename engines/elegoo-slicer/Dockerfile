# Test-only Linux x86-64 release CLI. Never run AppRun, mount FUSE or launch the GUI.
FROM ubuntu@sha256:2cdbdced2e493da98397988c0b9d4da21e8d4e4294a9bda51ee17d2df95e246a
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
RUN --network=none --mount=type=bind,source=elegoo.AppImage,target=/input \
    echo '7b3b3f08e0d0d51bb472c85865d1be9b0c28385423daba1cb0c3b225d0101afc  /input' | sha256sum -c - && \
    unsquashfs -processors 2 -o 944632 -d /app /input bin lib resources/profiles/Elegoo \
        resources/profiles/Elegoo.json resources/profiles/BBL/cli_config.json resources/flush resources/info
COPY release.sha256 profiles.sha256 fixtures.py /
RUN --network=none --mount=type=bind,source=source.tar.gz,target=/source.tar.gz \
    cd /app && sha256sum -c /release.sha256 && \
    cd /app/resources && sha256sum -c /profiles.sha256 && \
    (cd profiles && find Elegoo -name '*.json' -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum) > /catalog && \
    echo '63bb7271dc594bafa8d1d933ded8cf2f1e5d384c039c5d9c1198ed31654a44af  /catalog' | sha256sum -c - && \
    echo '1a2786f66c7f52bc651a1a6151934905548e16f4d6fc976530fee29ad28c1163  /source.tar.gz' | sha256sum -c - && \
    mkdir /src /in && tar -C /src -xzf /source.tar.gz --strip-components=1 --wildcards \
        '*/resources/profiles/Elegoo*' '*/resources/profiles/BBL/cli_config.json' '*/resources/flush/*' '*/resources/info/*' && \
    python3 -I /fixtures.py /src/resources /in > /source.sha256 && \
    (cd /src/resources/profiles && sha256sum --quiet -c /catalog) && \
    cmp /source.sha256 /profiles.sha256 && rm -r /src
USER 65534:65534
ENV LC_ALL=C HOME=/tmp
RUN --network=none dpkg-query -W > /tmp/packages && \
    echo 'b5c34449ae584d03e44986385bb97e3e19820d8f45278b38db78ae3648725c4a  /tmp/packages' | sha256sum -c - && \
    LD_LIBRARY_PATH=/app/lib/orca-runtime:/app/bin /lib64/ld-linux-x86-64.so.2 --list /app/bin/elegoo-slicer > /tmp/loader && \
    awk '/ => / {print $3} /ld-linux/ {print $1}' /tmp/loader | sort | xargs sha256sum > /tmp/libraries && \
    echo '17264c0869a9928d388d27ab83d866eb54fa4ee6bb863d4165813d0295418ddb  /tmp/libraries' | sha256sum -c -
COPY capture.py check.py departure.py resolution.py schedule.py spiral.py pins.json /
