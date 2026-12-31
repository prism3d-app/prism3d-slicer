#!/bin/sh
# Build one native candidate from the verified host baseline. Never run it.
set -eu
[ "$#" -eq 0 ] || exit 2
. engines/orca-adapter/native.sh
arch=$(sh tools/ci/native-platform.sh)
require_native "linux/$arch"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
python3 -B -m engines.orca-adapter.reference_check base "$stage" "$arch"
cat engines/orca-adapter/portable.Dockerfile >> "$stage/Dockerfile"
sha256sum "$stage/Dockerfile" engines/orca-adapter/portable_build.py \
    engines/orca-adapter/fma_build.py engines/orca-adapter/contraction.py >&2
reference_build "linux/$arch" "$stage" --target portable-identities
cat "$stage/result/portable.sha256" "$stage/result/codegen.json"
