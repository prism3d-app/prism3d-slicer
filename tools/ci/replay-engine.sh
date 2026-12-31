#!/bin/sh
# Run one reviewed command. Leave raw CLI captures and browser reports on the runner.
set -eu
[ "$#" -eq 1 ] || exit 2
case "$1" in
    orca-contraction-build) exec sh engines/orca-adapter/contraction-build.sh ;;
    orca-contraction-replay) exec sh engines/orca-adapter/contraction-replay.sh ;;
    orca-fma-build) exec sh engines/orca-adapter/fma-build.sh ;;
    orca-fma-replay) exec sh engines/orca-adapter/fma-replay.sh ;;
    orca-portable-build) exec sh engines/orca-adapter/portable-build.sh ;;
    orca-portable-replay) exec sh engines/orca-adapter/portable-replay.sh ;;
    orca-reference-amd64) exec sh engines/orca-adapter/verify-reference.sh --amd64 ;;
    orca-reference-arm64) exec sh engines/orca-adapter/verify-reference.sh --arm64 ;;
    orca-compact-build)
        # Proposed digests only. Never pipe build output into a trusted lock.
        exec sh engines/orca-adapter/build.sh --compact
        ;;
    orca-extent-build) exec sh engines/orca-adapter/extent-build.sh ;;
    orca-sections-build) exec sh engines/orca-adapter/build.sh --sections ;;
    orca-sdk|orca-motion-amd64|orca-capacity|orca-compact-capacity|orca-extent-capacity|orca-sections-capacity|orca-tower)
        docker pull mcr.microsoft.com/playwright@sha256:6e51ecafc37cbc4a35e851b5610767561f89e7f0de7d2e91032b74a24f854199
        variant=segmented
        case "$1" in
            orca-tower) exec sh tools/ci/orca_cli/run.sh target/app --tower ;;
            orca-sdk) set -- ;;
            orca-motion-amd64) exec sh engines/orca-adapter/verify.sh --motion-amd64 ;;
            orca-capacity) set -- --capacity target/app ;;
            orca-compact-capacity|orca-extent-capacity|orca-sections-capacity)
                variant=${1#orca-}
                variant=${variant%-capacity}
                set -- "--$variant" --capacity target/app
                ;;
        esac
        report=$(mktemp)
        trap 'rm -f "$report"' EXIT
        sh engines/orca-adapter/verify.sh "$@" > "$report"
        jq -e --arg variant "$variant" --arg mode "${1-}" '
            select(.variant == $variant and .artifacts["plate.wasm"] == .capacity.pins.wasm) |
            select(.capacity.pins.worker != null and .artifacts["test.worker.js"] == .capacity.pins.worker) |
            select(.clientSha256 | strings | test("^[0-9a-f]{64}$")) |
            select(.status == "blocked" and .capacity.pins.wasm != null) |
            select($mode == "" or (.capacity.native != null and .u1.status == "blocked")) |
            select($variant != "sections" or (.capacity.sections.nine != null and .capacity.sections.wide != null)) |
            {status, variant, buildSha256, clientSha256, artifacts, browser, closed, peakBytes, noGo,
             downloads: (.jobs | map_values({printer: .recipe.selection.target.printer,
                 format: .recipe.selection.format, files: .raw, estimates, normalized, resources,
                 warningCodes: [.warnings[]?.code]})),
             bedTriggers: (.jobs | map_values(.bedTrigger)),
             native: .capacity.native, normalized: .capacity.nine.normalized, runs: .capacity.nine.runs,
             oneByteShort: .capacity.oneByteShort,
             standard: .capacity.standard, deadline: .capacity.deadline,
             blocked: (.u1.blocked? // null)} +
             (if $variant == "sections" then {sections: .capacity.sections} else {} end)' "$report"
        ;;
    orca-history) exec sh qualification/resources/run.sh --history ;;
    orca-paths-build) exec sh qualification/resources/run.sh --paths-build ;;
    orca-paths) exec sh qualification/resources/run.sh --paths ;;
    bambu) exec sh engines/bambu-studio/run.sh --compare ;;
    bambu-core) exec sh engines/bambu-studio/run.sh --core ;;
    bambu-observer) exec sh engines/bambu-studio/run.sh --observer ;;
    bambu-release) exec sh engines/bambu-studio/run.sh ;;
    prusa) exec sh engines/prusaslicer/verify.sh --wasm ;;
    prusa-optimized-build) exec sh engines/prusaslicer/verify.sh --optimized-build ;;
    prusa-optimized) exec sh engines/prusaslicer/verify.sh --optimized ;;
    prusa-compiler-build) exec sh engines/prusaslicer/verify.sh --compiler-build ;;
    prusa-compiler) exec sh engines/prusaslicer/verify.sh --compiler ;;
    prusa-surface-build) exec sh engines/prusaslicer/verify.sh --surface-build ;;
    prusa-surface) exec sh engines/prusaslicer/verify.sh --surface ;;
    prusa-pattern-build) exec sh engines/prusaslicer/verify.sh --pattern-build ;;
    prusa-pattern) exec sh engines/prusaslicer/verify.sh --pattern ;;
    prusa-singleton-build) exec sh engines/prusaslicer/verify.sh --singleton-build ;;
    prusa-singleton) exec sh engines/prusaslicer/verify.sh --singleton ;;
    prusa-config-build) exec sh engines/prusaslicer/verify.sh --config-build ;;
    prusa-config) exec sh engines/prusaslicer/verify.sh --config ;;
    prusa-snapshot) exec sh engines/prusaslicer/verify.sh --snapshot ;;
    prusa-config-wasm-build) exec sh engines/prusaslicer/verify.sh --config-wasm-build ;;
    prusa-config-wasm) exec sh engines/prusaslicer/verify.sh --config-wasm ;;
    prusa-stock-plan-build) exec sh engines/prusaslicer/verify.sh --stock-plan-build ;;
    prusa-stock-plan) exec sh engines/prusaslicer/verify.sh --stock-plan ;;
    prusa-export-link) exec sh engines/prusaslicer/verify.sh --export-link ;;
    snapmaker) exec sh engines/snapmaker-orca/run.sh --wasm ;;
    snapmaker-release) exec sh engines/snapmaker-orca/run.sh ;;
    snapmaker-walls-build) exec sh engines/snapmaker-orca/run.sh --walls-build ;;
    snapmaker-walls) exec sh engines/snapmaker-orca/run.sh --walls ;;
    snapmaker-fill-build) exec sh engines/snapmaker-orca/run.sh --fill-build ;;
    snapmaker-fill) exec sh engines/snapmaker-orca/run.sh --fill ;;
    snapmaker-scan-build) exec sh engines/snapmaker-orca/run.sh --scan-build ;;
    snapmaker-scan) exec sh engines/snapmaker-orca/run.sh --scan ;;
    snapmaker-draw-build) exec sh engines/snapmaker-orca/run.sh --draw-build ;;
    snapmaker-draw) exec sh engines/snapmaker-orca/run.sh --draw ;;
    snapmaker-singleton-build) exec sh engines/snapmaker-orca/run.sh --singleton-build ;;
    snapmaker-singleton) exec sh engines/snapmaker-orca/run.sh --singleton ;;
    elegoo) exec sh engines/elegoo-slicer/run.sh --paths ;;
    elegoo-release) exec sh engines/elegoo-slicer/run.sh ;;
    elegoo-print-build) exec sh engines/elegoo-slicer/print/run.sh ;;
    *) echo 'Unknown engine replay' >&2; exit 2 ;;
esac
