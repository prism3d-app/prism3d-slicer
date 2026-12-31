#!/bin/sh
# Build only. Never use a proposed digest as permission to run the artifact.
set -eu
. engines/orca-adapter/native.sh
case "$#:${1-}" in
    0:|1:--arm64) arch=arm64; kind=wasm ;;
    1:--amd64) arch=amd64; kind=wasm ;;
    1:--amd64-reference-build) arch=amd64; kind=native ;;
    1:--arm64-reference-build) arch=arm64; kind=native ;;
    *) exit 2 ;;
esac
platform=linux/$arch
require_native "$platform"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
python3 -B -m engines.orca-adapter.upstream "$kind" "$platform" "$stage"
dir=engines/orca-adapter
if [ "$kind" = native ]; then
    target=plate-identity
    out=$stage/result
else
    target=plate-artifacts
    out=target/orca-adapter
    rm -f "$out/catalog.json" "$out/plate.mjs" "$out/plate.wasm" "$out/test.worker.js"
fi
docker buildx build --platform "$platform" --target "$target" \
    --build-context init=tools/ci/orca_cli/candidate --build-context recipe="$stage" \
    --build-context adapter="$dir" --build-context family=families/slic3r \
    --output "type=local,dest=$out" -f "$stage/Dockerfile" engines/orca >&2
if [ "$kind" = native ]; then
    cat "$out/identity.sha256"
else
    bunx tsc --noEmit -p "$dir" >&2
    bun build "$dir/consumer.ts" "$dir/test.worker.ts" --target browser --outdir "$out" >&2
    (cd "$out" && shasum -a 256 catalog.json plate.mjs plate.wasm test.worker.js)
fi
