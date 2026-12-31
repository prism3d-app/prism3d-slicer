#!/bin/sh
# Combine upstream translation units, retaining unresolved references.
set -eu
case "$1" in
    native) cxx=g++; linker=ld; nm_tool="nm"; headers=/usr/include ;;
    wasm) cxx=em++; linker=wasm-ld; nm_tool="emnm"; headers=include ;;
    *) exit 2 ;;
esac
object=upstream-$1.o
inputs=$(dirname "$0")
src=$inputs/upstream/src
deps=$inputs/upstream/bundled_deps
set -- "$inputs"/libbgcode-*/src
bg=$1
set -- -std=c++17 -O2 -DNDEBUG -pthread -DUSE_TBB -DTBB_USE_CAPTURED_EXCEPTION=0 \
    -I"$headers" -I"$headers/eigen3" \
    -I"$inputs/generated" -I"$inputs/bg" -I"$bg" -I"$bg/LibBGCode" \
    -I"$src" -I"$src/libseqarrange/include" -I"$deps/admesh" -I"$deps/ankerl" \
    -I"$deps/libigl" -I"$deps/localesutils" -I"$deps/semver" -I"$deps/tcbspan"
if [ "$cxx" = em++ ]; then set -- "$@" -fwasm-exceptions; fi
for unit in Print Fill/FillRectilinear Feature/FuzzySkin/FuzzySkin GCode/GCodeProcessor PlaceholderParser; do
    "$cxx" "$@" -c "$src/libslic3r/$unit.cpp" -o "${unit##*/}.o"
done
"$linker" -r Print.o FillRectilinear.o FuzzySkin.o GCodeProcessor.o PlaceholderParser.o -o "$object"
"$nm_tool" -C --defined-only "$object" > symbols
grep -F ' T Slic3r::Print::process()' symbols
grep -F ' T Slic3r::FillRectilinear::fill_surface(' symbols
grep -F ' T Slic3r::FillMonotonic::fill_surface(' symbols
grep -F ' T Slic3r::Feature::FuzzySkin::fuzzy_polyline(' symbols
grep -F ' T Slic3r::GCodeProcessor::post_process()' symbols
grep -F ' T Slic3r::PlaceholderParser::apply_env_variables()' symbols
