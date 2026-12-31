
FROM portable-build AS plate-check
ARG TARGETARCH
COPY --from=recipe nine.stl /nine.stl
COPY --from=adapter portable-${TARGETARCH}.sha256 /reviewed.sha256
RUN --network=none cp /work/portable.sha256 /identity.sha256
