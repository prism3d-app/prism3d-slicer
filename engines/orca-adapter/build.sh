#!/bin/sh
# Run from the repository root. Reuse the pinned source stages and compatibility patches.
set -eu
. engines/orca-adapter/native.sh
arch=
if [ "$#" -gt 1 ]; then
    case "$#:$1:${2-}" in
        2:--sections:amd64|2:--compact:amd64|2:--sections:arm64|2:--compact:arm64) arch=$2 ;;
        *) exit 2 ;;
    esac
fi
case "${1-}" in
    --amd64|--amd64-reference-build) arch=amd64 ;;
    --arm64|--arm64-reference-build) arch=arm64 ;;
esac
platform=linux/${arch:-arm64}
require_native "$platform"
dir=engines/orca-adapter
probe=tools/ci/compare_orca_u1_trace
trial=tools/ci/compare_orca_u1_candidate
hatch=tools/ci/compare_orca_u1_crosshatch
cli=tools/ci/orca_cli
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
case "${1-}" in
    --amd64-reference-build|--arm64-reference-build)
        # No replay stages or fixture inputs. Export only checksums.
        python3 -B -m engines.orca-adapter.reference_build stage "$platform" "$stage"
        reference_build "$platform" "$stage" --target plate-identity
        python3 -B -m engines.orca-adapter.reference_build report "$platform" "$stage/result/identity.sha256"
        exit ;;
esac
# Explicit hosts share the guarded stages through smoke with reference_build.
# Keep implicit ARM64 builds aligned with the historical CLI comparison.
if [ -n "$arch" ]; then
    python3 -B -m engines.orca-adapter.amd64 "$platform" > "$stage/Dockerfile"
else
    cp engines/orca/Dockerfile "$stage/Dockerfile"
fi
cat "$probe/Dockerfile.append" "$trial/Dockerfile.append" \
    "$hatch/Dockerfile.append" "$cli/candidate/Dockerfile.append" "$cli/wipe/Dockerfile.append" \
    "$cli/channel/Dockerfile.append" "$dir/Dockerfile.append" >> "$stage/Dockerfile"
case "${1-}" in
    ""|--amd64|--arm64)
        target=plate-artifacts
        out=target/orca-adapter ;;
    --reference)
        target=plate-reference
        out=target/orca-adapter/reference
        node qualification/resources/reuse/fixtures.mjs "$stage" --full
        cat "$dir/reference.Dockerfile" >> "$stage/Dockerfile" ;;
    --compact)
        target=compact-artifacts
        out=target/orca-compact
        cat "$dir/compact.Dockerfile" >> "$stage/Dockerfile" ;;
    --sections)
        target=sections-artifacts
        out=target/orca-sections
        control=target/orca-extent
        python3 -B -m engines.orca-adapter.artifacts extent > "$stage/extent.lock"
        shift
        sh "$dir/extent-build.sh" "$@" >&2
        (cd "$control" && shasum -a 256 -c - >&2) < "$stage/extent.lock"
        cat "$dir/compact.Dockerfile" "$dir/sections/Dockerfile" >> "$stage/Dockerfile" ;;
    *) exit 2 ;;
esac
if [ "$target" != plate-reference ]; then
    # Each worker directory is shared across hosts. Never fill a partial
    # artifact export with files left by another build.
    rm -f "$out/catalog.json" "$out/plate.mjs" "$out/plate.wasm" "$out/test.worker.js"
fi
docker buildx build --platform "$platform" --target "$target" \
    --build-context probe="$probe" --build-context trial="$trial" --build-context hatch="$hatch" \
    --build-context init="$cli/candidate" --build-context wipe="$cli/wipe" --build-context channel="$cli/channel" \
    --build-context family=families/slic3r --build-context scratch-guard=qualification/resources/probe \
    --build-context memory=qualification/resources/export --build-context tower="$cli/tower" \
    --build-context records=qualification/resources/history \
    --build-context meshes="$stage" --build-context adapter="$dir" --output "type=local,dest=$out" \
    -f "$stage/Dockerfile" engines/orca >&2
if [ "$target" = compact-artifacts ]; then
    # Keep the original worker import and output directory untouched.
    # Stage at the same depth so shared SDK imports resolve identically.
    cp "$dir/consumer.ts" "$dir/selection.ts" "$dir/port.ts" "$dir/tsconfig.json" "$out/"
    sed 's|"../../target/orca-adapter/plate.mjs"|"./plate.mjs"|' "$dir/test.worker.ts" > "$out/test.worker.ts"
    grep -Fq 'import create from "./plate.mjs";' "$out/test.worker.ts"
elif [ "$target" = sections-artifacts ]; then
    cmp "$control/catalog.json" "$out/catalog.json" >&2
    if cmp -s "$control/plate.wasm" "$out/plate.wasm"; then
        echo 'Expected a distinct section-reuse module.' >&2
        exit 1
    fi
    cp "$control/consumer.ts" "$control/selection.ts" "$control/port.ts" \
        "$control/tsconfig.json" "$control/extent.ts" "$dir/sections.ts" "$out/"
    sed 's|from "\./extent";|from "./sections";|' "$control/test.worker.ts" > "$out/test.worker.ts"
    grep -Fq 'import { bind, type Native } from "./sections";' "$out/test.worker.ts"
else
    exit 0
fi

bunx tsc --noEmit -p "$out" >&2
bun build "$out/consumer.ts" "$out/test.worker.ts" --target browser --outdir "$out" >&2
# Build only: print proposed identities for review. Never install a lock.
if [ "$target" = sections-artifacts ]; then
    echo 'Proposed section-reuse SDK digests (build only):' >&2
fi
(cd "$out" && shasum -a 256 catalog.json plate.mjs plate.wasm test.worker.js)
