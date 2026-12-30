
# Same native contraction sites as #78, but no per-move stderr tracing
# added here. Use the original reference driver, not the adapter binding.
FROM contracted AS plate-native
USER root
COPY --from=channel source.sha256 .
RUN --network=none sha256sum -c source.sha256 && \
    echo 'set_source_files_properties(${ORCA_SRC}/src/libslic3r/Flow.cpp PROPERTIES COMPILE_OPTIONS "-ffp-contract=on")' >> engine/CMakeLists.txt && \
    echo 'set_source_files_properties(${ORCA_SRC}/deps_src/clipper2/Clipper2Lib/src/clipper.engine.cpp TARGET_DIRECTORY Clipper2 PROPERTIES COMPILE_OPTIONS "-ffp-contract=on")' >> engine/CMakeLists.txt && \
    cmake --build native-build --target libslic3r -j1
COPY --from=tower source.sha256 fillet.patch ./
RUN --network=none sha256sum -c source.sha256 && git apply --unidiff-zero fillet.patch
COPY --from=adapter catalog.py targets.json reference.patch ./
COPY --from=init metadata.patch .
RUN --network=none echo '7a4dd4447e6c0ae4b30bda959cec396a0a5d49c57c2ff13f872cbea3037d7a55  engine/reference.cpp' | sha256sum -c - && \
    python3 -B -c 'from inputs import *; apply_exact(Path.cwd(), Path("metadata.patch").read_bytes()); apply_exact(Path.cwd(), Path("reference.patch").read_bytes())' && \
    python3 -B catalog.py orca/resources/profiles /resources && \
    echo 'd04138d38e554d050c06930bb4b000fb68e9c0d7565fc11d7a1426b6eb3e2e9c  /resources/catalog.json' | sha256sum -c - && \
    cmake --build native-build --target reference -j1 && sha256sum native-build/reference
COPY --from=meshes nine.stl /nine.stl
USER 10001
RUN --network=none --mount=type=tmpfs,target=/tmp,size=268435456 \
    set -eu; echo '3786d02ed6092b6200472e7d1982a3b0c7518da3c318929d00d170f274ab6228  /nine.stl' | sha256sum -c -; \
    echo 'e5e1ce950ab4af408482a17ace76d95644285a12157fecd76b6b8ed148ea84bd  native-build/reference' | sha256sum -c -; \
    sha256sum native-build/reference > /evidence/plate.sha256; \
    timeout -k 5 60 native-build/reference pair 2>/dev/null; \
    timeout -k 5 480 native-build/reference nine 2>/dev/null

FROM scratch AS plate-reference
COPY --from=plate-native /evidence/plate.sha256 /evidence/pair.* /evidence/nine.* /
