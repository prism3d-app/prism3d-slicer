#!/bin/sh
# No caller-supplied binaries, modified-kernel variants or app checkout.
set -eu
[ "$#" = 2 ] || exit 2
case "$2" in amd64|arm64) ;; *) exit 2 ;; esac
case "$1" in
    orca-sdk|orca-sdk-diagnostics)
        experiment=$1 arch=$2
        docker pull --platform "linux/$arch" mcr.microsoft.com/playwright@sha256:6e51ecafc37cbc4a35e851b5610767561f89e7f0de7d2e91032b74a24f854199 >&2
        set --
        if [ "$arch" = amd64 ]; then set -- "$@" --amd64; fi
        if [ "$experiment" = orca-sdk-diagnostics ]; then set -- "$@" --diagnostics; fi
        exec sh engines/orca-adapter/verify.sh "$@" ;;
    orca-sdk-build)
        exec sh engines/orca-adapter/build.sh "--$2" ;;
    orca-reference)
        exec sh engines/orca-adapter/build.sh "--$2-reference-build" ;;
    prusa-stock)
        exec sh engines/prusaslicer/verify.sh "--$2-stock-build" ;;
    *) exit 2 ;;
esac
