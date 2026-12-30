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
support=tools/ci/orca_cli/support
tower=tools/ci/orca_cli/tower
test -f node_modules/playwright-core/package.json
build() {
    target=$1
    shift
    extra=/dev/null
    case "$target" in
        ledge-*|tower-*) extra="$support/Dockerfile.append"
            set -- --build-context support="$support" --build-context mesh="$out/mesh" ;;
    esac
    variant=/dev/null
    case "$target" in
        tower-*) variant="$tower/Dockerfile.append"
            set -- "$@" --build-context tower="$tower" ;;
    esac
    cat engines/orca/Dockerfile "$probe/Dockerfile.append" "$trial/Dockerfile.append" \
        "$hatch/Dockerfile.append" "$init/Dockerfile.append" "$wipe/Dockerfile.append" \
        "$channel/Dockerfile.append" "$extra" "$variant" |
        docker buildx build --platform linux/arm64 --target "$target" -f - "$@" \
            --build-context probe="$probe" --build-context trial="$trial" \
            --build-context hatch="$hatch" --build-context init="$init" \
            --build-context wipe="$wipe" --build-context channel="$channel" \
            --output "type=local,dest=$out" engines/orca
}
chromium() {
    docker run --rm --pull never --network none --read-only -u pwuser \
        --tmpfs /tmp:rw,size=512m --memory=2g --cpus=2 --cap-drop ALL \
        --security-opt=no-new-privileges -v "$PWD/node_modules/playwright-core:/node_modules/playwright-core:ro" \
        -v "$out:/input:ro" -w /input "$@" \
        mcr.microsoft.com/playwright@sha256:6e51ecafc37cbc4a35e851b5610767561f89e7f0de7d2e91032b74a24f854199 \
        timeout 270 node /probe/browser.cjs --candidate
}
if [ "${2-}" = --support ] || [ "${2-}" = --tower ]; then
    (cd "$out/mesh" && shasum -a 256 -c -) < "$support/mesh.sha256"
    build ledge-browser
    (cd "$out" && shasum -a 256 -c -) < "$support/worker.sha256"
    chromium -v "$PWD/$support:/probe:ro" > "$out/support.json"
    build ledge-native
    if [ "$2" = --tower ]; then
        build tower-browser
        (cd "$out/tower" && shasum -a 256 -c -) < "$tower/worker.sha256"
        chromium -v "$PWD/$support:/probe:ro" -v "$out/tower/support:/input/support:ro" \
            > "$out/tower/support.json"
        build tower-native
    fi
    exit 0
fi
build cli-evidence
python3 -B engines/orca/native/verify.py "$out/native"
(cd "$out/stock" && shasum -a 256 -c -) < engines/orca/browser.sha256
(cd "$out" && shasum -a 256 -c -) < "$trial/controls.sha256"
(cd "$out" && shasum -a 256 -c -) < "$hatch/workers.sha256"
(cd "$out" && shasum -a 256 -c -) < "$init/worker.sha256"

# Keep the stock slot; run the preceding build once and the candidate twice.
browser() {
    chromium -v "$PWD/$probe:/probe:ro" \
        -v "$PWD/$init/slice.mjs:/probe/slice.mjs:ro" \
        -v "$out/$1:/input/instrumented:ro" -v "$out/$2:/input/candidate:ro"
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
