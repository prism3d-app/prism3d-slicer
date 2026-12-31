#!/bin/sh
# Opt-in comparison, from repository root. No package installation or device access.
set -eu
mode=
platform=linux/arm64
full_arch=
build=
memory=4g
guard=240
variant=segmented
out=target/orca-adapter
usage() {
    echo 'Usage: sh engines/orca-adapter/verify.sh --sdk-full amd64|arm64 | --amd64 | --motion-amd64 | [[--compact] --capacity] [APP] | (--extent|--sections) --capacity APP' >&2
    exit 2
}
case "${1-}" in
    --sdk-full)
        [ "$#" -eq 2 ] || usage
        case "$2" in amd64) build=--amd64 ;; arm64) ;; *) usage ;; esac
        full_arch=$2
        platform=linux/$full_arch
        set -- --capacity ;;
    --amd64|--motion-amd64)
        [ "$#" -eq 1 ] || usage
        platform=linux/amd64
        build=--amd64
        if [ "$1" = --motion-amd64 ]; then
            mode=--motion
            memory=5g
            guard=1200
        fi
        shift ;;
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
    sh "$src/build.sh" "$build" >&2
    bunx tsc --noEmit -p "$src" >&2
    bun build "$src/consumer.ts" "$src/test.worker.ts" --target browser --outdir "$out" >&2
fi
mkdir "$temp/web"
cp "$out/test.worker.js" "$out/plate.mjs" "$out/plate.wasm" "$out/catalog.json" "$temp/web/"
echo "Observed $platform $variant artifacts:" >&2
(cd "$temp/web" && shasum -a 256 catalog.json plate.mjs plate.wasm test.worker.js >&2)
(cd "$temp/web" && shasum -a 256 -c - >&2) < "$temp/lock"
rm "$temp/web/plate.mjs"
# Keep the pinned worker build intact. Run only the external client's bundle,
# never the in-tree consumer built alongside the worker or a previous fallback.
sh tools/ci/build-sdk-consumer.sh >&2
cp target/sdk-browser/orca/consumer.js "$temp/web/"
if [ -n "$full_arch" ]; then
    . engines/orca-adapter/native.sh
    mkdir "$temp/reference" "$temp/portable"
    capture_plates "$temp/reference" "$full_arch" reference_check
    capture_plates "$temp/portable" "$full_arch" portable_replay
elif [ "$mode" = --capacity ]; then
    sh "$src/build.sh" --reference >&2
elif [ "$mode" = --motion ]; then
    . engines/orca-adapter/native.sh
    require_native "$platform"
    capture_plates "$temp" amd64 reference_check
    # Node reads only the two exports. Neither is in the page asset map.
    cp "$temp/result/pair.gcode" "$temp/result/nine.gcode" "$temp/web/"
fi
docker run --platform "$platform" --rm --pull never --network none --read-only --user pwuser --tmpfs /tmp:rw,size=512m \
    --memory="$memory" --memory-swap="$memory" --cpus=2 --pids-limit=256 --cap-drop ALL \
    --security-opt no-new-privileges -e HOME=/tmp \
    -v "$PWD/node_modules:/project/node_modules:ro" \
    -v "$temp/web:/project/target/orca-adapter:ro" \
    -v "$PWD/$src/browser.mjs:/project/$src/browser.mjs:ro" \
    -v "$PWD/$src/motion.mjs:/project/$src/motion.mjs:ro" \
    -v "$PWD/$src/coverage.mjs:/project/$src/coverage.mjs:ro" \
    -v "$PWD/$src/memory.mjs:/project/$src/memory.mjs:ro" \
    -v "$PWD/qualification/resources:/project/qualification/resources:ro" \
    -w /project mcr.microsoft.com/playwright@sha256:6e51ecafc37cbc4a35e851b5610767561f89e7f0de7d2e91032b74a24f854199 \
    timeout "$guard" node "$src/browser.mjs" "$mode" "$platform" > "$temp/capture.json"
if [ -n "$full_arch" ]; then
    python3 -B -m engines.orca-adapter.sdk_full "$temp" "$full_arch"
elif [ "$mode" = --motion ]; then
    python3 -B -m engines.orca-adapter.motion_check "$temp"
else
    python3 -B -m engines.orca-adapter.evidence "$variant" "$temp/capture.json" "$platform" "$@"
fi
