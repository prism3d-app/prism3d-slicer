#!/bin/sh
set -eu
[ "$#" -eq 1 ]
variant=$1
case "$variant" in
    native) cflags="-O2"; cxxflags="$cflags" ;;
    wasm) cflags="-O2 -pthread"; cxxflags="$cflags -fwasm-exceptions" ;;
    *) exit 2 ;;
esac

prefix="/geometry-deps/$variant"
mkdir "/work/$variant-math"
cd "/work/$variant-math"
tar -xjf /work/gmp.tar.bz2
tar -xjf /work/mpfr.tar.bz2

configure_and_install() {
    if [ "$variant" = wasm ]; then
        emconfigure ./configure --host=wasm32-unknown-emscripten --build="$(./config.guess)" \
            "--prefix=$prefix" --disable-shared "CFLAGS=$cflags" "CXXFLAGS=$cxxflags" "$@"
        emmake make -j3 install
    else
        ./configure "--prefix=$prefix" --disable-shared "CFLAGS=$cflags" "CXXFLAGS=$cxxflags" "$@"
        make -j3 install
    fi
}

# Update only the target-triplet helpers for WASM. The newer copies are
# already pinned in the MPFR input; no arithmetic sources are changed.
if [ "$variant" = wasm ]; then
    cp mpfr-4.2.1/config.sub mpfr-4.2.1/config.guess gmp-6.2.1/
fi
(cd gmp-6.2.1 && configure_and_install --disable-assembly --enable-cxx)
(cd mpfr-4.2.1 && configure_and_install "--with-gmp=$prefix")
