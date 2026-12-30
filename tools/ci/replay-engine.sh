#!/bin/sh
# Run one reviewed command. Leave raw CLI captures and browser reports on the runner.
set -eu
[ "$#" -eq 1 ] || exit 2
case "$1" in
    orca-sdk|orca-capacity|orca-tower)
        docker pull mcr.microsoft.com/playwright@sha256:6e51ecafc37cbc4a35e851b5610767561f89e7f0de7d2e91032b74a24f854199
        if [ "$1" = orca-tower ]; then
            exec sh tools/ci/orca_cli/run.sh target/app --tower
        fi
        if [ "$1" = orca-capacity ]; then
            set -- --capacity target/app
        else
            set --
        fi
        report=$(mktemp)
        trap 'rm -f "$report"' EXIT
        sh engines/orca-adapter/verify.sh "$@" > "$report"
        jq -e --arg mode "${1-}" '
            select(.status == "blocked" and .capacity.pins.wasm != null) |
            select($mode == "" or (.capacity.native != null and .u1.status == "blocked")) |
            {status, browser, closed, peakBytes, noGo, pins: .capacity.pins,
             native: .capacity.native, runs: .capacity.nine.runs,
             deadline: .capacity.deadline, blocked: (.u1.blocked? // null)}' "$report"
        ;;
    orca-history) exec sh qualification/resources/run.sh --history ;;
    bambu) exec sh engines/bambu-studio/run.sh --compare ;;
    prusa) exec sh engines/prusaslicer/verify.sh --wasm ;;
    snapmaker) exec sh engines/snapmaker-orca/run.sh --wasm ;;
    elegoo) exec sh engines/elegoo-slicer/run.sh --paths ;;
    *) echo 'Unknown engine replay' >&2; exit 2 ;;
esac
