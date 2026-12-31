
# Append only to the reviewed native build. No predecessor control runs.
FROM plate-native AS plate-check
ARG TARGETARCH
COPY --from=recipe nine.stl /nine.stl
COPY --from=adapter reference-${TARGETARCH}.sha256 /reviewed.sha256
