#!/bin/sh
# Execute only the reviewed portable driver for this native host.
set -eu
[ "$#" -eq 0 ] || exit 2
. engines/orca-adapter/native.sh
arch=$(sh tools/ci/native-platform.sh)
require_native "linux/$arch"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
node qualification/resources/reuse/fixtures.mjs "$stage" --full >&2
python3 -B -m engines.orca-adapter.portable_replay stage "$stage" "$arch"
reference_build "linux/$arch" "$stage" --target plate-results --no-cache-filter plate-check
python3 -B -m engines.orca-adapter.portable_replay report "$stage/result" "$arch"
