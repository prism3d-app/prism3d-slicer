#!/bin/sh
# Opt-in comparison, from repository root. No package installation or device access.
set -eu
case $# in
    0|1) ;;
    *) echo 'Usage: sh engines/orca-adapter/verify.sh [APP]' >&2; exit 2 ;;
esac
src=engines/orca-adapter
out=target/orca-adapter
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
sh "$src/build.sh" >&2
bunx tsc --noEmit -p "$src" >&2
bun build "$src/consumer.ts" "$src/test.worker.ts" --target browser --outdir "$out" >&2
(cd "$out" && shasum -a 256 -c - >&2) < "$src/artifacts.sha256"
docker run --rm --pull never --network none --read-only --user pwuser --tmpfs /tmp:rw,size=512m \
    --memory=4g --memory-swap=4g --cpus=2 --pids-limit=256 --cap-drop ALL \
    --security-opt no-new-privileges -e HOME=/tmp \
    -v "$PWD/node_modules:/project/node_modules:ro" \
    -v "$PWD/$out:/project/$out:ro" \
    -v "$PWD/$src/browser.mjs:/project/$src/browser.mjs:ro" \
    -v "$PWD/qualification/resources/fixtures.mjs:/project/qualification/resources/fixtures.mjs:ro" \
    -w /project mcr.microsoft.com/playwright@sha256:6e51ecafc37cbc4a35e851b5610767561f89e7f0de7d2e91032b74a24f854199 \
    timeout 240 node "$src/browser.mjs" > "$temp/capture.json"
python3 -B -m engines.orca-adapter.evidence "$temp/capture.json" "$@"
