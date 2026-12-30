#!/bin/sh
# Opt-in comparison, from repository root. No package installation or device access.
set -eu
mode=
memory=4g
guard=240
variant=segmented
out=target/orca-adapter
usage() {
    echo 'Usage: sh engines/orca-adapter/verify.sh [[--compact] --capacity] [APP] | (--extent|--sections) --capacity APP' >&2
    exit 2
}
case "${1-}" in
    --compact|--extent|--sections)
        variant=${1#--}
        out=target/orca-$variant
        shift
        [ "${1-}" = --capacity ] || usage ;;
esac
if [ "${1-}" = --capacity ]; then
    shift
    mode=--capacity
    memory=5g
    guard=2100
fi
[ "$#" -le 1 ] || usage
case "${1-}" in --*) usage ;; esac
case "$variant" in extent|sections) [ -n "${1-}" ] || usage ;; esac
src=engines/orca-adapter
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
python3 -B -m engines.orca-adapter.artifacts "$variant" > "$temp/lock"
if [ "$variant" = extent ]; then
    sh "$src/extent-build.sh" >&2
elif [ "$variant" = compact ] || [ "$variant" = sections ]; then
    sh "$src/build.sh" "--$variant" >&2
else
    sh "$src/build.sh" >&2
    bunx tsc --noEmit -p "$src" >&2
    bun build "$src/consumer.ts" "$src/test.worker.ts" --target browser --outdir "$out" >&2
fi
(cd "$out" && shasum -a 256 -c - >&2) < "$temp/lock"
# Keep the pinned worker build intact. Run only the external client's bundle,
# never the in-tree consumer built alongside the worker or a previous fallback.
sh tools/ci/build-sdk-consumer.sh >&2
mkdir "$temp/web"
cp target/sdk-browser/orca/consumer.js "$out/test.worker.js" "$out/plate.wasm" "$out/catalog.json" "$temp/web/"
if [ -n "$mode" ]; then sh "$src/build.sh" --reference >&2; fi
docker run --rm --pull never --network none --read-only --user pwuser --tmpfs /tmp:rw,size=512m \
    --memory="$memory" --memory-swap="$memory" --cpus=2 --pids-limit=256 --cap-drop ALL \
    --security-opt no-new-privileges -e HOME=/tmp \
    -v "$PWD/node_modules:/project/node_modules:ro" \
    -v "$temp/web:/project/target/orca-adapter:ro" \
    -v "$PWD/$src/browser.mjs:/project/$src/browser.mjs:ro" \
    -v "$PWD/$src/memory.mjs:/project/$src/memory.mjs:ro" \
    -v "$PWD/qualification/resources:/project/qualification/resources:ro" \
    -w /project mcr.microsoft.com/playwright@sha256:6e51ecafc37cbc4a35e851b5610767561f89e7f0de7d2e91032b74a24f854199 \
    timeout "$guard" node "$src/browser.mjs" "$mode" > "$temp/capture.json"
python3 -B -m engines.orca-adapter.evidence "$variant" "$temp/capture.json" "$@"
