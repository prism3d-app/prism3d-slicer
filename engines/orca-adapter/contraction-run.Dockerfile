
FROM contraction-build AS contraction-run
COPY --from=recipe nine.stl /nine.stl
COPY --from=adapter contraction.sha256 /reviewed.sha256
RUN --network=none install -d -o 10001 /evidence
USER 10001
RUN --network=none --mount=type=tmpfs,target=/tmp,size=268435456 \
    set -eu; cmp /reviewed.sha256 matrix.sha256; \
    sha256sum -c matrix.sha256; \
    echo '1f20673d343b48e3ea0eccbb30b3e9953d6fa6541becd4796fe64dd26851194f  objects.json' | sha256sum -c -; \
    echo '3786d02ed6092b6200472e7d1982a3b0c7518da3c318929d00d170f274ab6228  /nine.stl' | sha256sum -c -; \
    bash -ec 'ulimit -f 163840; \
        while read -r digest driver; do \
            echo "Running $driver" >&2; \
            timeout -k 5 60 "$driver" pair </dev/null >/dev/null 2>&1; \
            timeout -k 5 480 "$driver" nine </dev/null >/dev/null 2>&1; \
            mkdir "/evidence/${driver#matrix/}"; \
            mv /evidence/pair.* /evidence/nine.* "/evidence/${driver#matrix/}/"; \
        done < matrix.sha256'

FROM scratch AS contraction-results
COPY --from=contraction-run /work/matrix.sha256 /
COPY --from=contraction-run /evidence/ /
