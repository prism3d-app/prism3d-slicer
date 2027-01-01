#!/bin/sh
# Replay only a reviewed upstream build, optionally against the native capture.
set -eu
native=
case "$#:${1-}:${2-}" in
    0::) arch=arm64; suite=smoke ;;
    1:--amd64:) arch=amd64; suite=smoke ;;
    1:--diagnostics:) arch=arm64; suite=diagnostics ;;
    2:--amd64:--diagnostics) arch=amd64; suite=diagnostics ;;
    3:--amd64:--compare-native) arch=amd64; suite=smoke; native=${3:?Missing native capture} ;;
    *) echo 'Usage: verify.sh [--amd64] [--diagnostics] | --amd64 --compare-native CAPTURE' >&2; exit 2 ;;
esac
if [ -n "$native" ] && [ ! -f "$native" ]; then
    echo 'Missing native capture archive.' >&2
    exit 2
fi
src=engines/orca-adapter
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
# A pristine rebuild can propose identities. A missing or stale review is
# still a hard failure before execution, never an automatic trust-on-first-use.
sh "$src/build.sh" "--$arch" >&2
python3 -B -m engines.orca-adapter.artifacts > "$temp/lock"
mkdir "$temp/web"
out=target/orca-adapter
cp "$out/test.worker.js" "$out/plate.mjs" "$out/plate.wasm" "$out/catalog.json" "$temp/web/"
(cd "$temp/web" && shasum -a 256 -c - >&2) < "$temp/lock"
rm "$temp/web/plate.mjs"
sh tools/ci/build-sdk-consumer.sh >&2
cp target/sdk-browser/orca/consumer.js "$temp/web/"
if [ "$suite" = smoke ]; then
    sh "$src/pack-browser.sh" "$temp/orca.tgz" >&2
    sh tools/ci/build-orca-handoff.sh "$temp/orca.tgz" "$temp/web" >&2
fi
set -- "linux/$arch" "$suite"
if [ -n "$native" ]; then set -- "$@" --installed-box; fi
docker run --platform "linux/$arch" --rm --pull never --network none --read-only --user pwuser --tmpfs /tmp:rw,size=512m \
    --memory=4g --memory-swap=4g --cpus=2 --pids-limit=256 --cap-drop ALL \
    --security-opt no-new-privileges -e HOME=/tmp \
    -v "$PWD/node_modules:/project/node_modules:ro" \
    -v "$temp/web:/project/target/orca-adapter:ro" \
    -v "$PWD/$src/browser.mjs:/project/$src/browser.mjs:ro" \
    -v "$PWD/qualification/resources:/project/qualification/resources:ro" \
    -w /project mcr.microsoft.com/playwright@sha256:6e51ecafc37cbc4a35e851b5610767561f89e7f0de7d2e91032b74a24f854199 \
    timeout 240 node "$src/browser.mjs" "$@" > "$temp/capture.json"
python3 -B -m engines.orca-adapter.evidence "$temp/capture.json" "linux/$arch" "$suite"
if [ -n "$native" ]; then
    python3 -B qualification/comparisons/native-orca/compare.py "$native" "$temp/capture.json"
fi
