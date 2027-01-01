#!/bin/sh
set -eu

install_dep() {
    source=$1
    shift
    emcmake cmake -S "$source" -B "${source%%/*}-build" \
        -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/wasm-deps \
        -DCMAKE_POLICY_VERSION_MINIMUM=3.5 -DBUILD_SHARED_LIBS=OFF \
        -DCMAKE_FIND_ROOT_PATH=/wasm-deps -DCMAKE_PREFIX_PATH=/wasm-deps \
        -DCMAKE_C_FLAGS="-pthread -fwasm-exceptions" -DCMAKE_CXX_FLAGS="-pthread -fwasm-exceptions" "$@"
    cmake --build "${source%%/*}-build" -j3 --target install
}

for archive in expat.zip qhull.zip json.zip; do unzip -q "$archive"; done
tar -xzf nlopt.tgz
git -C libexpat-R_2_4_3 apply /work/prusa/deps/+EXPAT/EXPAT.patch
git -C json-3.12.0 apply /work/prusa/deps/+json/json.patch

install_dep libexpat-R_2_4_3/expat -DEXPAT_BUILD_TOOLS=OFF -DEXPAT_BUILD_EXAMPLES=OFF \
    -DEXPAT_BUILD_TESTS=OFF -DEXPAT_BUILD_DOCS=OFF
install_dep qhull-8.1-alpha3 -DBUILD_APPLICATIONS=OFF -DQHULL_ENABLE_TESTING=OFF -DBUILD_STATIC_LIBS=ON
install_dep nlopt-2.5.0 -DNLOPT_TESTS=OFF -DNLOPT_PYTHON=OFF -DNLOPT_OCTAVE=OFF -DNLOPT_MATLAB=OFF \
    -DNLOPT_GUILE=OFF -DNLOPT_SWIG=OFF
install_dep json-3.12.0 -DJSON_BuildTests=OFF -DJSON_ImplicitConversions=OFF
install_dep cereal-1.3.0 -DJUST_INSTALL_CEREAL=ON -DBUILD_TESTS=OFF
install_dep eigen-3.3.7 -DBUILD_TESTING=OFF
install_dep libjpeg-turbo-3.0.1 -DENABLE_SHARED=OFF -DWITH_SIMD=OFF
cp -r /work/headers/nanosvg /wasm-deps/include/
