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
COPY inputs.py deps.patch /work/
RUN --network=none cd /work && python3 -B inputs.py deps.patch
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
COPY core.patch .
COPY tbb/ engine/shims/tbb-serial/tbb/
RUN --network=none python3 -B inputs.py core.patch && \
    ln -s occt_stub.hxx engine/shims/occt/Standard_TypeDef.hxx && \
    ln -s occt_stub.hxx engine/shims/occt/Standard_Handle.hxx && \
    emcmake cmake -G Ninja -C prefix-st/share/orcawasm/initial-cache.cmake \
    -S engine -B build -DORCA_SRC=/work/orca -DCMAKE_CXX_FLAGS_RELEASE="-O2 -DNDEBUG"

FROM configured AS core
RUN --network=none cmake --build build --target libslic3r -j8

FROM core AS smoke
COPY profiles.py u1.sha256 ./
RUN --network=none python3 -B profiles.py && \
    cp -r orca/resources/info resources/
COPY u1.patch .
COPY smoke.cmake engine/cmake/
COPY smoke.cpp engine/
RUN --network=none python3 -B inputs.py u1.patch && \
    echo 'include(smoke)' >> engine/CMakeLists.txt && cmake --build build --target u1 -j6

# Link the same compiled bridge and core to a single-use, geometry-only worker entry.
FROM smoke AS worker
COPY browser.cmake engine/cmake/
COPY browser.cpp engine/
RUN --network=none echo 'include(browser)' >> engine/CMakeLists.txt && \
    cmake --build build --target browser -j6 && cd build && wc -c browser.* && sha256sum browser.*
COPY browser.sha256 build/
RUN --network=none cd build && sha256sum --check browser.sha256

FROM scratch AS browser
COPY --from=worker /work/build/browser.mjs /work/build/browser.wasm /

# Sensitivity trial only. Override one resolved value before validation,
# not the initial layer, preset files, or the locked stock worker above.
FROM worker AS fine-worker
COPY fine.patch .
RUN --network=none python3 -B inputs.py fine.patch && \
    cmake --build build --target browser -j6 && cd build && sha256sum browser.mjs browser.wasm
COPY browser-fine.sha256 build/
RUN --network=none cd build && sha256sum --check browser-fine.sha256

FROM scratch AS browser-fine
COPY --from=fine-worker /work/build/browser.mjs /work/build/browser.wasm /

# Rebuild the same source closure for Linux arm64 in a separate prefix.
# No AppImage, Wasm objects, network or external model in the reference.
FROM smoke AS native-deps
ENV CC="/emsdk/upstream/bin/clang --target=aarch64-linux-gnu" \
    CXX="/emsdk/upstream/bin/clang++ --target=aarch64-linux-gnu" \
    CMAKE_INSTALL_PREFIX=/work/native-prefix CMAKE_PREFIX_PATH=/work/native-prefix
COPY native/dependencies.patch native/
RUN --network=none python3 -B inputs.py native/dependencies.patch && \
    bash engine/deps/build-deps.sh boost eigen cereal cgal nlopt libnoise qhull jpeg
WORKDIR /work/deps-src
# libpng invokes the C preprocessor without Clang's explicit target argument.
RUN --network=none export CC=gcc && \
    tar xf /emsdk/upstream/emscripten/cache/ports/zlib.3.2.tar.gz && \
    tar xf /emsdk/upstream/emscripten/cache/ports/libpng.6.58.tar.gz && \
    cmake -G Ninja -S zlib-1.3.2 -B native-z -DCMAKE_INSTALL_PREFIX=$CMAKE_INSTALL_PREFIX \
      -DCMAKE_BUILD_TYPE=Release -DZLIB_BUILD_SHARED=OFF -DZLIB_BUILD_TESTING=OFF && \
    cmake --build native-z --target install -j8 && \
    cmake -G Ninja -S libpng-1.6.58 -B native-png -DCMAKE_INSTALL_PREFIX=$CMAKE_INSTALL_PREFIX \
      -DCMAKE_BUILD_TYPE=Release -DPNG_SHARED=OFF -DPNG_TESTS=OFF -DPNG_TOOLS=OFF && \
    cmake --build native-png --target install -j8 && \
    cmake -G Ninja -S expat-2.10.0 -B native-expat -DCMAKE_INSTALL_PREFIX=$CMAKE_INSTALL_PREFIX \
      -DCMAKE_BUILD_TYPE=Release -DEXPAT_SHARED_LIBS=OFF -DEXPAT_DTD=ON -DEXPAT_GE=ON \
      -DEXPAT_BUILD_TOOLS=OFF -DEXPAT_BUILD_EXAMPLES=OFF -DEXPAT_BUILD_TESTS=OFF -DEXPAT_BUILD_DOCS=OFF && \
    cmake --build native-expat --target install -j8
WORKDIR /work

FROM native-deps AS native-core
COPY native/CMakeLists.txt engine/
RUN --network=none cmake -G Ninja -S engine -B native-build -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_CXX_FLAGS_RELEASE="-O2 -DNDEBUG" && cmake --build native-build --target libslic3r -j6 -- -k0

FROM native-core AS native
COPY native/reference.cpp native/reference.cmake engine/
COPY native/reference.sha256 .
RUN --network=none echo 'include(reference.cmake)' >> engine/CMakeLists.txt && \
    cmake --build native-build --target reference -j5 && \
    sha256sum --check reference.sha256 && \
    ln -s /work/resources /resources && install -d -o 10001 /evidence && \
    sha256sum native-build/reference > /evidence/native.sha256
USER 10001
RUN --network=none --mount=type=tmpfs,target=/tmp,size=268435456 \
    timeout 60 native-build/reference original && timeout 60 native-build/reference moved
COPY native/verify.py .
RUN --network=none python3 -B verify.py /evidence

FROM scratch AS comparison
COPY --from=native /evidence/ /

# Keep the harness separate from all sources, build state and credentials.
FROM emscripten/emsdk@sha256:ee03ae8611b1f71584b8419bb0edcecbde7c1003a6d45269049bbb51df1227bd AS proof
WORKDIR /proof
COPY --from=smoke /work/build/u1.js /work/build/u1.wasm ./
RUN --network=none gzip -n -9 -k u1.js u1.wasm && wc -c u1.* && sha256sum u1.*
COPY smoke.sha256 .
RUN --network=none sha256sum --check smoke.sha256
USER 10001
CMD ["timeout", "--kill-after=2s", "60s", "node", "--permission", "--allow-fs-read=/proof/u1.js", "--allow-fs-read=/proof/u1.wasm", "u1.js"]
