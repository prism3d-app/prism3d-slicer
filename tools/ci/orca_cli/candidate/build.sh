#!/bin/sh
# From orca_cli/run.sh; build only the experiment, never the release CLI.
set -eu
out=$1
probe=tools/ci/compare_orca_u1_trace
trial=tools/ci/compare_orca_u1_candidate
hatch=tools/ci/compare_orca_u1_crosshatch
init=tools/ci/orca_cli/candidate
wipe=tools/ci/orca_cli/wipe
channel=tools/ci/orca_cli/channel
test -f node_modules/playwright-core/package.json
build() {
    cat engines/orca/Dockerfile "$probe/Dockerfile.append" "$trial/Dockerfile.append" \
        "$hatch/Dockerfile.append" "$init/Dockerfile.append" "$wipe/Dockerfile.append" \
        "$channel/Dockerfile.append" |
        docker buildx build --platform linux/arm64 --target "$1" -f - \
            --build-context probe="$probe" --build-context trial="$trial" \
            --build-context hatch="$hatch" --build-context init="$init" \
            --build-context wipe="$wipe" --build-context channel="$channel" \
            --output "type=local,dest=$out" engines/orca
}
build cli-evidence
python3 -B engines/orca/native/verify.py "$out/native"
(cd "$out/stock" && shasum -a 256 -c -) < engines/orca/browser.sha256
(cd "$out" && shasum -a 256 -c -) < "$trial/controls.sha256"
(cd "$out" && shasum -a 256 -c -) < "$hatch/workers.sha256"
(cd "$out" && shasum -a 256 -c -) < "$init/worker.sha256"

# Keep the stock slot; run the preceding build once and the candidate twice.
browser() {
    docker run --rm --pull never --network none --read-only -u pwuser \
        --tmpfs /tmp:rw,size=512m --memory=2g --cpus=2 --cap-drop ALL \
        --security-opt=no-new-privileges -v "$PWD/node_modules/playwright-core:/node_modules/playwright-core:ro" \
        -v "$out:/input:ro" -v "$PWD/$probe:/probe:ro" -w /input \
        -v "$PWD/$init/slice.mjs:/probe/slice.mjs:ro" \
        -v "$out/$1:/input/instrumented:ro" -v "$out/$2:/input/candidate:ro" \
        mcr.microsoft.com/playwright@sha256:6e51ecafc37cbc4a35e851b5610767561f89e7f0de7d2e91032b74a24f854199 \
        timeout 270 node /probe/browser.cjs --candidate
}
browser ties initialized > "$out/worker.json"
if [ "${2-}" = --wipe ] || [ "${2-}" = --channel ]; then
    # Separate targets keep the incremental native and wasm compiles serial.
    build wipe-native
    build wipe-browser
    (cd "$out" && shasum -a 256 -c -) < "$wipe/worker.sha256"
    browser initialized fused > "$out/fused.json"
fi
if [ "${2-}" = --channel ]; then
    build channel-matrix
    build channel-browser
    (cd "$out" && shasum -a 256 -c -) < "$channel/worker.sha256"
    browser fused geometry > "$out/geometry.json"
fi
