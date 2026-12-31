#!/bin/sh
# Shared by the build-only and verified SDK commands.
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
