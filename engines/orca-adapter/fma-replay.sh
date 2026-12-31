#!/bin/sh
# Only run the fixed AMD64 experiment; no user-selected inputs or binaries.
set -eu
[ "$#" -eq 0 ] || exit 2
. engines/orca-adapter/native.sh
require_native linux/amd64
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
node qualification/resources/reuse/fixtures.mjs "$stage" --full >&2
python3 -B -m engines.orca-adapter.fma_replay stage "$stage"
reference_build linux/amd64 "$stage" --target fma-results --no-cache-filter fma-run
python3 -B -m engines.orca-adapter.fma_replay report "$stage/result"
