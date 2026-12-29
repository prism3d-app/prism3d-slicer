# Disposable linux/arm64 feasibility build only. No application or printer runtime.
FROM emscripten/emsdk@sha256:ee03ae8611b1f71584b8419bb0edcecbde7c1003a6d45269049bbb51df1227bd AS deps
WORKDIR /work
ENV ORCA_EMSDK=/emsdk ORCA_WASM_ROOT=/work ORCA_SRC=/work/orca JOBS=8 VARIANT=st

ADD --checksum=sha256:f0055ad0369bf2e372955ba55128d000cfcc21777057806015b45e4accbebf23 https://codeload.github.com/ninja-build/ninja/tar.gz/refs/tags/v1.13.1 ninja.tar.gz
RUN --network=none tar xzf ninja.tar.gz && \
    cmake -S ninja-1.13.1 -B ninja -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF && \
    cmake --build ninja -j8 && cp ninja/ninja /usr/local/bin/

# Only Muon3D's source build support, serial shims and selected C++ helpers.
# Neither their Orca gitlink nor their host, generated profiles or binaries.
ADD --checksum=sha256:e222601cf4883ffb40019a757085e5aa74dd8a68091481f808351171dbd256f6 https://codeload.github.com/Muon-3D/muon3d-slicer-engine/tar.gz/207d6dd47db10fa61afd51e854b8ffd54043943b port.tar.gz
RUN --network=none tar xzf port.tar.gz --strip-components=1 --wildcards \
    '*/engine/*' '*/LICENSE' '*/NOTICE' '*/THIRD-PARTY-NOTICES.md'
# embuilder verifies both archives against SHA-512 in the pinned SDK.
RUN bash engine/deps/build-deps.sh ports

WORKDIR /work/deps-src
ADD --checksum=sha256:4d27e9efed0f6f152dc28db6430b9d3dfb40c0345da7342eaa5a987dde57bd95 https://github.com/boostorg/boost/releases/download/boost-1.84.0/boost-1.84.0.tar.gz boost.tar.gz
RUN --network=none tar xzf boost.tar.gz && bash ../engine/deps/build-deps.sh boost
ADD --checksum=sha256:eebd737d9b7f0199647ba5c1f9f6c7a3d0651aacef9c2fd4dedc52da6c25edbe https://github.com/CGAL/cgal/releases/download/v6.2.1/CGAL-6.2.1.zip CGAL.zip
ADD --checksum=sha256:0dbb1f9e3aaad66f352c03227d8c983f6f0b49e0b07e71a7300f4abcc01aee12 https://gitlab.com/libeigen/eigen/-/archive/5.0.1/eigen-5.0.1.zip eigen.zip
ADD --checksum=sha256:71642cb54658e98c8f07a0f0d08bf9766f1c3771496936f6014169d3726d9657 https://github.com/USCiLab/cereal/archive/refs/tags/v1.3.0.zip cereal.zip
ADD --checksum=sha256:c6dd7a5701fff8ad5ebb45a3dc8e757e61d52658de3918e38bab233e7fd3b4ae https://github.com/stevengj/nlopt/archive/v2.5.0.tar.gz nlopt.tar.gz
ADD --checksum=sha256:96ffd6cc47898dd8147aab53d7d1b1911b507d9dbaecd5613ca2649468afd8b6 https://github.com/SoftFever/Orca-deps-libnoise/archive/refs/tags/1.0.zip libnoise.zip
ADD --checksum=sha256:a378e9a39e718e289102c20d45632f873bfdc58a7a5f924246ea4b176e185f1e https://github.com/qhull/qhull/archive/v8.0.2.zip qhull.zip
ADD --checksum=sha256:1b4c2cb6cba1ca5e53b9e85eeeab02154cab4b70894c96e97a9c747a26d19d63 https://github.com/libjpeg-turbo/libjpeg-turbo/archive/refs/tags/3.2.0.zip jpeg.zip
COPY tools/ci/orca_wasm/deps.patch /work/
RUN --network=none cd /work && git apply --unidiff-zero deps.patch
RUN --network=none unzip -q '*.zip' && mv Orca-deps-libnoise-1.0 libnoise-1.0 && \
    tar xzf nlopt.tar.gz && bash ../engine/deps/build-deps.sh eigen cereal cgal nlopt libnoise qhull jpeg handoff

# 2.5.5 no longer bundles Expat. Use Orca's deps/EXPAT pin and entity guards.
ADD --checksum=sha256:5466a341f9c692ef7a958a6881311be597f8e1ce345984cf78414f54793dea4c https://github.com/libexpat/libexpat/releases/download/R_2_10_0/expat-2.10.0.tar.gz expat.tar.gz
RUN --network=none tar xzf expat.tar.gz && \
    emcmake cmake -G Ninja -C ../prefix-st/share/orcawasm/initial-cache.cmake \
      -S expat-2.10.0 -B expat -DCMAKE_INSTALL_PREFIX=/work/prefix-st \
      -DEXPAT_SHARED_LIBS=OFF -DEXPAT_DTD=ON -DEXPAT_GE=ON -DEXPAT_BUILD_TOOLS=OFF \
      -DEXPAT_BUILD_EXAMPLES=OFF -DEXPAT_BUILD_TESTS=OFF -DEXPAT_BUILD_DOCS=OFF && \
    cmake --build expat --target install

WORKDIR /work
ADD --checksum=sha256:8c0c649bae39cabcba78e89a1b639043bcd1f4b70e363eb17ce3724ef1a5602c https://codeload.github.com/OrcaSlicer/OrcaSlicer/tar.gz/3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a orca.tar.gz
RUN --network=none mkdir orca && tar xzf orca.tar.gz -C orca --strip-components=1 && \
    bash engine/deps/build-deps.sh verify

FROM deps AS configured
COPY tools/ci/orca_wasm/core.patch .
COPY tools/ci/orca_wasm/tbb/ engine/shims/tbb-serial/tbb/
RUN --network=none git apply --unidiff-zero core.patch && \
    ln -s occt_stub.hxx engine/shims/occt/Standard_TypeDef.hxx && \
    ln -s occt_stub.hxx engine/shims/occt/Standard_Handle.hxx && \
    emcmake cmake -G Ninja -C prefix-st/share/orcawasm/initial-cache.cmake \
    -S engine -B build -DORCA_SRC=/work/orca -DCMAKE_CXX_FLAGS_RELEASE="-O2 -DNDEBUG"

FROM configured AS core
RUN --network=none cmake --build build --target libslic3r -j8

FROM core AS smoke
COPY tools/process.py tools/
COPY tools/ci/orca_u1_inputs.py tools/ci/
COPY apps/slicer/service/src/orca/stock/u1.sha256 apps/slicer/service/src/orca/stock/
RUN --network=none python3 -B -c 'from pathlib import Path; from tools.ci.orca_u1_inputs import stage; stage(Path("resources/profiles"), source=Path("orca/resources/profiles"))' && \
    cp -r orca/resources/info resources/
COPY tools/ci/orca_wasm/u1.patch .
COPY tools/ci/orca_wasm/smoke.cmake engine/cmake/
COPY tools/ci/orca_wasm/smoke.cpp engine/
RUN --network=none git apply --unidiff-zero u1.patch && \
    echo 'include(smoke)' >> engine/CMakeLists.txt && cmake --build build --target u1 -j6

# Link the same compiled bridge and core to a single-use, geometry-only worker entry.
FROM smoke AS worker
COPY tools/ci/orca_wasm/browser.cmake engine/cmake/
COPY tools/ci/orca_wasm/browser.cpp engine/
RUN --network=none echo 'include(browser)' >> engine/CMakeLists.txt && \
    cmake --build build --target browser -j6 && cd build && wc -c browser.* && sha256sum browser.*
COPY tools/ci/orca_wasm/browser.sha256 build/
RUN --network=none cd build && sha256sum --check browser.sha256

FROM scratch AS browser
COPY --from=worker /work/build/browser.mjs /work/build/browser.wasm /

# Keep the harness separate from all sources, build state and credentials.
FROM emscripten/emsdk@sha256:ee03ae8611b1f71584b8419bb0edcecbde7c1003a6d45269049bbb51df1227bd AS proof
WORKDIR /proof
COPY --from=smoke /work/build/u1.js /work/build/u1.wasm ./
RUN --network=none gzip -n -9 -k u1.js u1.wasm && wc -c u1.* && sha256sum u1.*
COPY tools/ci/orca_wasm/smoke.sha256 .
RUN --network=none sha256sum --check smoke.sha256
USER 10001
CMD ["timeout", "--kill-after=2s", "60s", "node", "--permission", "--allow-fs-read=/proof/u1.js", "--allow-fs-read=/proof/u1.wasm", "u1.js"]
