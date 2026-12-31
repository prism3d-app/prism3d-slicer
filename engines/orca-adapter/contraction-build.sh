#!/bin/sh
# No fixtures, launches, browser build, or executable export.
set -eu
[ "$#" -eq 0 ] || exit 2
. engines/orca-adapter/native.sh
require_native linux/arm64
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
python3 -B -m engines.orca-adapter.reference_check base "$stage" arm64
cat engines/orca-adapter/contraction.Dockerfile >> "$stage/Dockerfile"
sha256sum "$stage/Dockerfile" engines/orca-adapter/contraction.py >&2
reference_build linux/arm64 "$stage" --target contraction-identities
cat "$stage/result/matrix.sha256" "$stage/result/objects.json"
