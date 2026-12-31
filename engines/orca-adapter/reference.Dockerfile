
# A native source control, not the browser binding or an official release.
FROM native AS plate-native
COPY --from=init metadata.patch .
COPY --from=adapter reference.patch .
RUN --network=none python3 -B - <<'PY'
from pathlib import Path
from inputs import apply_exact

for name in ("metadata.patch", "reference.patch"):
    apply_exact(Path.cwd(), Path(name).read_bytes())
PY
RUN --network=none echo 'include(reference.cmake)' >> engine/CMakeLists.txt && \
    cmake --build native-build --target reference -j5 && \
    python3 -B kernel.py native && \
    ln -s /work/plate-data /resources && \
    LC_ALL=C readelf -h native-build/reference > /header && \
    grep -Eq '^  Class: +ELF64$' /header && \
    grep -Eq '^  Machine: +@ELF@$' /header && \
    sha256sum engine/reference.cpp engine/bridge/cli_config.cpp engine/CMakeLists.txt \
        native-build/build.ninja /resources/catalog.json native-build/reference > /identity.sha256

FROM scratch AS plate-identity
COPY --from=plate-native /identity.sha256 /
