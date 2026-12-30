#!/bin/sh
# Opt-in comparison, from repository root. No package installation or device access.
set -eu
mode=
memory=4g
guard=240
if [ "${1-}" = --capacity ]; then
    shift
    mode=--capacity
    memory=5g
    guard=2100
fi
case $# in
    0|1) ;;
    *) echo 'Usage: sh engines/orca-adapter/verify.sh [--capacity] [APP]' >&2; exit 2 ;;
esac
src=engines/orca-adapter
out=target/orca-adapter
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
sh "$src/build.sh" >&2
bunx tsc --noEmit -p "$src" >&2
bun build "$src/consumer.ts" "$src/test.worker.ts" --target browser --outdir "$out" >&2
(cd "$out" && shasum -a 256 -c - >&2) < "$src/artifacts.sha256"
# Mount only the test host inputs, never the independent native results.
mkdir "$temp/web"
cp "$out/consumer.js" "$out/test.worker.js" "$out/plate.wasm" "$out/catalog.json" "$temp/web/"
if [ -n "$mode" ]; then sh "$src/build.sh" --reference >&2; fi
docker run --rm --pull never --network none --read-only --user pwuser --tmpfs /tmp:rw,size=512m \
    --memory="$memory" --memory-swap="$memory" --cpus=2 --pids-limit=256 --cap-drop ALL \
    --security-opt no-new-privileges -e HOME=/tmp \
    -v "$PWD/node_modules:/project/node_modules:ro" \
    -v "$temp/web:/project/$out:ro" \
    -v "$PWD/$src/browser.mjs:/project/$src/browser.mjs:ro" \
    -v "$PWD/qualification/resources:/project/qualification/resources:ro" \
    -w /project mcr.microsoft.com/playwright@sha256:6e51ecafc37cbc4a35e851b5610767561f89e7f0de7d2e91032b74a24f854199 \
    timeout "$guard" node "$src/browser.mjs" "$mode" > "$temp/capture.json"
python3 -B -m engines.orca-adapter.evidence "$temp/capture.json" "$@"
