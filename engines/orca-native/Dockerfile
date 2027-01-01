# syntax=docker/dockerfile:1@sha256:572cebbc2b15e6f84c077742952674889cb63cd5e9b80abdffcbe587b6f19183
# Use the same pinned headless dependency set as the independent reference.
# No vendor or caller inputs are present during the networked installs.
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
COPY --chmod=0444 reference.py executor.py /opt/orca-native/
RUN --network=none --mount=type=bind,source=vendor.AppImage,target=/vendor.AppImage \
    --mount=type=bind,source=source.tar.gz,target=/source.tar.gz \
    test "$BUILDPLATFORM" = "$TARGETPLATFORM" && test "$(dpkg --print-architecture)" = "$TARGETARCH" && \
    python3 -IB /opt/orca-native/reference.py extract "$TARGETARCH" /vendor.AppImage /source.tar.gz /app && \
    python3 -IB -c 'import sys; sys.path.insert(0, "/opt/orca-native"); import executor; executor.stage_catalog()'

FROM runtime
COPY --from=extract /app /app
COPY --from=extract /opt/orca-native /opt/orca-native
WORKDIR /app
USER 65534:65534
# Stay PID 1 in the private PID namespace, and keep the CLI in the same
# timeout-managed process group so expiry cannot leave a background job.
ENTRYPOINT ["/usr/bin/env", "-i", "PATH=/usr/bin:/bin", "LC_ALL=C", "/usr/bin/timeout", "-k", "2", "45", "/usr/bin/python3", "-IB", "/opt/orca-native/executor.py"]
