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
ENV LC_ALL=C HOME=/tmp
COPY release.sha256 /
RUN --network=none --mount=type=bind,source=vendor.AppImage,target=/image \
    echo '6d87682e140862ebbcbb223d7854f3cc5919ba57d73f12ceeb57668d21407d94  /image' | sha256sum -c - && \
    echo '686967b38817155d81110c9a1ee01c875fda8e8477d31f76e81a9a55ced8ea19  /release.sha256' | sha256sum -c - && \
    cut -c67- /release.sha256 > /paths && \
    unsquashfs -processors 2 -no-xattrs -no-wildcards -extract-file /paths -o 944632 -d /app /image && \
    cd /app && test -z "$(find . ! -type f ! -type d)" && \
    find bin resources -type f | sort | xargs -d '\n' sha256sum > /actual && \
    cmp /release.sha256 /actual
# Check the entire manufacturer catalog against the gitlink, without adding
# other printers to the CLI's search path. The index is pinned above.
RUN --network=none --mount=type=bind,source=vendor.AppImage,target=/image \
    unsquashfs -processors 1 -no-xattrs -o 944632 -d /check /image resources/profiles/Snapmaker && \
    cd /check/resources/profiles && test -z "$(find . ! -type f ! -type d)" && \
    find Snapmaker -type f -name '*.json' -print0 > /paths && sort -z /paths > /sorted && \
    xargs -0 sha256sum < /sorted > /catalog && \
    echo 'cd536d02083360fd019134ab18bb9c93bd78e1c23633ca8a1c3f47656a1e66bc  /catalog' | sha256sum -c - && \
    cd / && rm -r /check
USER 65534:65534
# The ELF's RUNPATH ends with an empty component. Keep cwd read-only and off scratch.
WORKDIR /app
RUN --network=none dpkg-query -W > /tmp/packages && \
    echo 'b5c34449ae584d03e44986385bb97e3e19820d8f45278b38db78ae3648725c4a  /tmp/packages' | sha256sum -c - && \
    /lib64/ld-linux-x86-64.so.2 --list /app/bin/snapmaker-orca > /tmp/loader && \
    awk '/ => / {print $3} /ld-linux/ {print $1}' /tmp/loader | sort | xargs sha256sum > /var/tmp/libraries && \
    echo '619b0a33cc667b7201944d33d1bfc5c2a6c16b7700b60411ebcdd6ccd8c65777  /var/tmp/libraries' | sha256sum -c -
COPY in/ /in/
RUN --network=none cd / && sha256sum in/* > /tmp/inputs && \
    echo 'fae52b33a377f4098d165b96f60e5fbd2b7de161d69a27aa1d3cd8e2d9c7d3e6  /tmp/inputs' | sha256sum -c -
COPY moved.stl /in/
RUN --network=none echo 'e29c854f4635a1cbbf0d3ff630d7562cd2f7919977bb9ffb4113cd2d36cf2437  /in/moved.stl' | sha256sum -c -
COPY capture.py diagnostics.py factory.py pipeline.py project.py /usr/lib/python3/dist-packages/qualification/snapmaker/
COPY pins.json /
ENTRYPOINT ["timeout", "-k", "5", "90", "python3", "-IB", "-m"]
