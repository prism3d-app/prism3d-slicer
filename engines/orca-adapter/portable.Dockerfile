
FROM plate-native AS portable-build
ARG TARGETARCH
COPY --from=adapter reference-${TARGETARCH}.sha256 /reviewed.sha256
COPY --from=adapter contraction.py fma_build.py portable_build.py ./
RUN --network=none cmp /reviewed.sha256 /identity.sha256 && \
    sha256sum -c /reviewed.sha256 && \
    LC_ALL=C python3 -B portable_build.py "$TARGETARCH"

FROM scratch AS portable-identities
COPY --from=portable-build /work/portable.sha256 /work/codegen.json /
