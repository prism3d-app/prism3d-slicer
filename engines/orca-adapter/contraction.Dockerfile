
FROM plate-native AS contraction-build
COPY --from=adapter reference-arm64.sha256 contraction.py ./
RUN --network=none cmp reference-arm64.sha256 /identity.sha256 && \
    sha256sum -c reference-arm64.sha256 && \
    LC_ALL=C python3 -B contraction.py

FROM scratch AS contraction-identities
COPY --from=contraction-build /work/matrix.sha256 /work/objects.json /
