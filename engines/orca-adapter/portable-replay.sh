#!/bin/sh
# Execute only the reviewed portable driver for this native host.
set -eu
[ "$#" -eq 0 ] || exit 2
. engines/orca-adapter/native.sh
arch=$(sh tools/ci/native-platform.sh)
require_native "linux/$arch"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
capture_plates "$stage" "$arch" portable_replay
python3 -B -m engines.orca-adapter.portable_replay report "$stage/result" "$arch"
