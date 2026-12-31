#!/bin/sh
# App-independent SDK replays or build-only measurements.
set -eu
[ "$#" = 2 ] || exit 2
case "$1:$2" in
    orca-sdk:amd64|orca-sdk:arm64|orca-sdk-full:amd64|orca-sdk-full:arm64|orca-sdk-sections:amd64|orca-sdk-sections:arm64)
        docker pull --platform "linux/$2" mcr.microsoft.com/playwright@sha256:6e51ecafc37cbc4a35e851b5610767561f89e7f0de7d2e91032b74a24f854199 >&2
        if [ "$1" != orca-sdk ]; then
            exec sh engines/orca-adapter/verify.sh "--${1#orca-}" "$2"
        fi
        if [ "$2" = amd64 ]; then
            exec sh engines/orca-adapter/verify.sh --amd64
        fi
        exec sh engines/orca-adapter/verify.sh ;;
    orca-reference:amd64|orca-reference:arm64)
        exec sh engines/orca-adapter/build.sh "--$2-reference-build" ;;
    prusa-stock:amd64|prusa-stock:arm64)
        exec sh engines/prusaslicer/verify.sh "--$2-stock-build" ;;
    *) exit 2 ;;
esac
