
FROM fma-build AS fma-run
COPY --from=recipe nine.stl /nine.stl
COPY --from=adapter fma.sha256 /reviewed.sha256
COPY --from=adapter fma_cpu.py ./
RUN --network=none install -d -o 10001 /evidence
USER 10001
RUN --network=none --mount=type=tmpfs,target=/tmp,size=268435456 \
    set -eu; python3 -B fma_cpu.py; \
    cmp /reviewed.sha256 fma.sha256; sha256sum -c fma.sha256; \
    echo '2a8c66232b5d6c3eee0df1a8419727a7a26c1f62f287bf8ecbd4bb786400c978  fma.json' | sha256sum -c -; \
    echo '3786d02ed6092b6200472e7d1982a3b0c7518da3c318929d00d170f274ab6228  /nine.stl' | sha256sum -c -; \
    bash -ec 'ulimit -f 163840; \
        while read -r digest driver; do \
            echo "Running $driver" >&2; \
            timeout -k 5 60 "$driver" pair </dev/null >/dev/null 2>&1; \
            timeout -k 5 480 "$driver" nine </dev/null >/dev/null 2>&1; \
            mkdir "/evidence/${driver#fma/}"; \
            mv /evidence/pair.* /evidence/nine.* "/evidence/${driver#fma/}/"; \
        done < fma.sha256'

FROM scratch AS fma-results
COPY --from=fma-run /work/fma.sha256 /
COPY --from=fma-run /evidence/ /
