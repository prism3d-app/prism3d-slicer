#!/bin/sh
# No caller-selected executable, subset, fixture or output lock.
set -eu
[ "$#" -eq 0 ] || exit 2
. engines/orca-adapter/native.sh
require_native linux/arm64
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
node qualification/resources/reuse/fixtures.mjs "$stage" --full >&2
python3 -B -m engines.orca-adapter.contraction_replay stage "$stage"
reference_build linux/arm64 "$stage" --target contraction-results --no-cache-filter contraction-run
python3 -B -m engines.orca-adapter.contraction_replay report "$stage/result"
