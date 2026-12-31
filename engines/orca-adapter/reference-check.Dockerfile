
# Append only to the reviewed native build. No predecessor control runs.
FROM plate-native AS plate-check
ARG TARGETARCH
COPY --from=recipe nine.stl /nine.stl
COPY --from=adapter reference-${TARGETARCH}.sha256 /reviewed.sha256
RUN --network=none install -d -o 10001 /evidence
USER 10001
RUN --network=none --mount=type=tmpfs,target=/tmp,size=268435456 \
    set -eu; cat /identity.sha256 >&2; cmp /reviewed.sha256 /identity.sha256; \
    sha256sum -c /reviewed.sha256; \
    echo '3786d02ed6092b6200472e7d1982a3b0c7518da3c318929d00d170f274ab6228  /nine.stl' | sha256sum -c -; \
    bash -ec 'ulimit -f 163840; \
        echo "Running pair (60 s)" >&2; \
        timeout -k 5 60 native-build/reference pair >/dev/null 2>/evidence/pair.trace; \
        echo "Running nine (480 s)" >&2; \
        timeout -k 5 480 native-build/reference nine >/dev/null 2>&1'

FROM scratch AS plate-results
COPY --from=plate-check /identity.sha256 /evidence/pair.* /evidence/nine.* /
