#!/bin/sh
# Run one fixed comparison. Leave raw captures on the runner.
set -eu
[ "$#" -eq 1 ] || exit 2
case "$1" in
    orca-generic-comparison) exec sh qualification/comparisons/native-orca/compare.sh ;;
    prusa-native-reference) exec python3 -B -m engines.prusaslicer.reference.run ;;
    prusa-threaded-probe) exec sh engines/prusaslicer/threaded/run.sh ;;
    prusa-headless-wasm) exec sh engines/prusaslicer/threaded/engine/run.sh ;;
    prusa-packed-sdk) exec sh engines/prusaslicer/threaded/engine/run.sh --sdk ;;
    prusa-mini-comparison) exec python3 -B -m engines.prusaslicer.reference.run --compare-sdk ;;
    bambu-stock-3mf) exec sh engines/bambu-studio/stock/run.sh ;;
    bambu-stock-cad) exec sh engines/bambu-studio/stock/run.sh --cad ;;
    bambu-stock-contours) exec sh engines/bambu-studio/stock/run.sh --contours ;;
    bambu-stock-slice) exec sh engines/bambu-studio/stock/run.sh --slice ;;
    bambu-stock-chromium) exec sh engines/bambu-studio/stock/run.sh --chromium ;;
    bambu-packed-sdk) exec sh engines/bambu-studio/stock/run.sh --sdk ;;
    bambu-h3c-native-comparison) exec sh engines/bambu-studio/stock/run.sh --compare-sdk ;;
    bambu-release) exec sh engines/bambu-studio/run.sh ;;
    snapmaker-release) exec sh engines/snapmaker-orca/run.sh ;;
    elegoo-release) exec sh engines/elegoo-slicer/run.sh ;;
    *) echo 'Unknown engine replay' >&2; exit 2 ;;
esac
