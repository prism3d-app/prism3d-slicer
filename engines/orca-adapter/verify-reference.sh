#!/bin/sh
# Run the reviewed pair/nine driver only, never a caller-supplied binary.
set -eu
case "$#:${1-}" in
    1:--arm64|1:--amd64) arch=${1#--} ;;
    *) echo 'Usage: sh engines/orca-adapter/verify-reference.sh --amd64|--arm64' >&2; exit 2 ;;
esac
. engines/orca-adapter/native.sh
require_native "linux/$arch"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
node qualification/resources/reuse/fixtures.mjs "$stage" --full >&2
python3 -B -m engines.orca-adapter.reference_check stage "$stage" "$arch"
reference_build "linux/$arch" "$stage" --target plate-results --no-cache-filter plate-check
python3 -B -m engines.orca-adapter.reference_check report "$stage/result" "$arch"
