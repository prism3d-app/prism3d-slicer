#!/bin/sh
# Run from the repository root. There is no eligible planner replay.
set -eu
case "$#:${1-}" in
    1:--amd64-stock-build|1:--arm64-stock-build)
        requested=${1#--}
        arch=$(sh tools/ci/native-platform.sh "${requested%-stock-build}")
        exec python3 -B -m engines.prusaslicer.stock.build "$arch"
        ;;
    *)
        echo 'Only upstream object inspection is supported. Modified Prusa experiments are historical (7e49db8).' >&2
        echo "usage: sh $0 --amd64-stock-build|--arm64-stock-build" >&2
        exit 2 ;;
esac
