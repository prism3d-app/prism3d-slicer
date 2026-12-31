
FROM plate-native AS fma-build
COPY --from=adapter reference-amd64.sha256 contraction.py fma_build.py ./
RUN --network=none cmp reference-amd64.sha256 /identity.sha256 && \
    sha256sum -c reference-amd64.sha256 && \
    LC_ALL=C python3 -B fma_build.py

FROM scratch AS fma-identities
COPY --from=fma-build /work/fma.sha256 /work/fma.json /
