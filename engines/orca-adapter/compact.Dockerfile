
# Start with the actual #97 link, never the resource diagnostic or native driver.
FROM plate-core AS compact-plate
COPY --from=adapter artifacts.sha256 compact.py ./
COPY --from=records history.patch ./
RUN --network=none python3 -B compact.py && \
    echo 'target_link_options(plate PRIVATE -sMAXIMUM_MEMORY=2047MB)' >> engine/CMakeLists.txt && \
    cmake --build build --target plate -j1

FROM scratch AS compact-artifacts
COPY --from=compact-plate /work/build/plate.mjs /work/build/plate.wasm /work/plate-data/catalog.json /
