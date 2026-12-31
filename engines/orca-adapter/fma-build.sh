#!/bin/sh
# Build only. No CPU-dependent driver may run during identity collection.
set -eu
[ "$#" -eq 0 ] || exit 2
. engines/orca-adapter/native.sh
require_native linux/amd64
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
python3 -B -m engines.orca-adapter.reference_check base "$stage" amd64
cat engines/orca-adapter/fma.Dockerfile >> "$stage/Dockerfile"
sha256sum "$stage/Dockerfile" engines/orca-adapter/fma_build.py engines/orca-adapter/contraction.py >&2
reference_build linux/amd64 "$stage" --target fma-identities
cat "$stage/result/fma.sha256" "$stage/result/fma.json"
