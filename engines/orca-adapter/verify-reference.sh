#!/bin/sh
# Run the reviewed pair/nine driver only, never a caller-supplied binary.
set -eu
if [ "$#" -ne 1 ] || [ "$1" != --amd64 ]; then
    echo 'Usage: sh engines/orca-adapter/verify-reference.sh --amd64' >&2
    exit 2
fi
. engines/orca-adapter/native.sh
require_native linux/amd64
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
node qualification/resources/reuse/fixtures.mjs "$stage" --full >&2
python3 -B -m engines.orca-adapter.reference_check stage "$stage"
reference_build linux/amd64 "$stage" --target plate-results --no-cache-filter plate-check
python3 -B -m engines.orca-adapter.reference_check report "$stage/result"
