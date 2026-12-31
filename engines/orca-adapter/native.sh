#!/bin/sh
# Sourced by the build-only and locked replay commands, from the repository root.
require_native() {
    case "$1" in
        linux/amd64) runner=X64 ;;
        linux/arm64) runner=ARM64 ;;
        *) exit 2 ;;
    esac
    if [ "${GITHUB_ACTIONS-}" = true ] || [ -n "${RUNNER_ARCH+x}${RUNNER_OS+x}" ]; then
        [ "${RUNNER_OS-}/${RUNNER_ARCH-}" = "Linux/$runner" ] || {
            echo "Expected a native Linux/$runner runner" >&2
            exit 2
        }
    fi
    sh tools/ci/native-platform.sh "${1#linux/}" >&2
}

reference_build() {
    platform=$1
    stage=$2
    shift 2
    cli=tools/ci/orca_cli
    docker buildx build --platform "$platform" "$@" \
        --build-context init="$cli/candidate" --build-context wipe="$cli/wipe" \
        --build-context channel="$cli/channel" --build-context tower="$cli/tower" \
        --build-context recipe="$stage" --build-context adapter=engines/orca-adapter \
        --output "type=local,dest=$stage/result" -f "$stage/Dockerfile" engines/orca >&2
}

# Each driver has a separate build and lock, but the same uncached plate checks.
capture_plates() {
    node qualification/resources/reuse/fixtures.mjs "$1" --full >&2
    python3 -B -m "engines.orca-adapter.$3" stage "$1" "$2"
    reference_build "linux/$2" "$1" --target plate-results --no-cache-filter plate-check
}
