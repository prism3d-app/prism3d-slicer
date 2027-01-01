# syntax=docker/dockerfile:1@sha256:572cebbc2b15e6f84c077742952674889cb63cd5e9b80abdffcbe587b6f19183
# Headless dependency set from the earlier stock Orca CLI control. No vendor
# inputs are present during the networked dependency installation.
FROM debian:trixie-slim@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979 AS runtime
COPY snapshot.sources /etc/apt/sources.list.d/debian.sources
RUN apt-get update --error-on=any && apt-get install -y --no-install-recommends \
        python3 libwebkit2gtk-4.1-0 libgtk-3-0t64 libgl1 libegl1 libopengl0 \
        libgstreamer-plugins-base1.0-0 libsecret-1-0 libmspack0 libavformat61 \
        libavcodec61 libswscale8 libavutil59 libsm6 libice6 \
    && rm -rf /var/lib/apt/lists/*

FROM runtime AS extract
RUN apt-get update --error-on=any && apt-get install -y --no-install-recommends squashfs-tools \
    && rm -rf /var/lib/apt/lists/*
ARG BUILDPLATFORM
ARG TARGETPLATFORM
ARG TARGETARCH
COPY reference.py /reference.py
RUN --network=none --mount=type=bind,source=vendor.AppImage,target=/vendor.AppImage \
    --mount=type=bind,source=source.tar.gz,target=/source.tar.gz \
    test "$BUILDPLATFORM" = "$TARGETPLATFORM" && test "$(dpkg --print-architecture)" = "$TARGETARCH" && \
    env -i PATH=/usr/bin:/bin LC_ALL=C \
        python3 -IB /reference.py extract "$TARGETARCH" /vendor.AppImage /source.tar.gz /app

FROM runtime
COPY --from=extract /app /app
# The host stages files in a private directory with umask 077. The
# container reads these fixed public inputs without inheriting that mode.
# Create the parent explicitly: COPY --chmod fixes the file, not its directory.
RUN --network=none install -d -m 0755 /in
COPY --chmod=0444 reference.py /reference.py
COPY --chmod=0444 box.stl /in/box.stl
# Keep cwd away from writable scratch (including for ELF loader search paths).
WORKDIR /app
USER 65534:65534
ENTRYPOINT ["/usr/bin/env", "-i", "PATH=/usr/bin:/bin", "LC_ALL=C", "/usr/bin/timeout", "-k", "5", "90", "/usr/bin/python3", "-IB", "/reference.py", "capture"]
