# One local kit, no dependency on the original build stage or engine tree.
FROM emscripten/emsdk@sha256:ee03ae8611b1f71584b8419bb0edcecbde7c1003a6d45269049bbb51df1227bd AS relinked
COPY relink.sh expected.sha256 /
COPY work/ /work/
COPY emsdk/upstream/emscripten/cache/sysroot/lib/wasm32-emscripten/ /emsdk/upstream/emscripten/cache/sysroot/lib/wasm32-emscripten/
WORKDIR /work/build
RUN --network=none echo '86c5747c7e4f59b02aaa49dac01b9d7842523ed6b0b708d566838a1929a1989e  /relink.sh' | sha256sum -c - && \
    sh /relink.sh && sha256sum -c /expected.sha256

FROM scratch AS output
COPY --from=relinked /work/build/browser.mjs /work/build/browser.wasm /
