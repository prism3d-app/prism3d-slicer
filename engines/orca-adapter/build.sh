#!/bin/sh
# Run from the repository root. Reuse the pinned source stages and compatibility patches.
set -eu
case "$(docker info --format '{{.Architecture}}')" in
    aarch64|arm64) ;;
    *) echo 'Use native ARM64 Docker' >&2; exit 2 ;;
esac
dir=engines/orca-adapter
probe=tools/ci/compare_orca_u1_trace
trial=tools/ci/compare_orca_u1_candidate
hatch=tools/ci/compare_orca_u1_crosshatch
cli=tools/ci/orca_cli
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
cat engines/orca/Dockerfile "$probe/Dockerfile.append" "$trial/Dockerfile.append" \
    "$hatch/Dockerfile.append" "$cli/candidate/Dockerfile.append" "$cli/wipe/Dockerfile.append" \
    "$cli/channel/Dockerfile.append" "$dir/Dockerfile.append" > "$stage/Dockerfile"
docker buildx build --platform linux/arm64 --target plate-artifacts \
    --build-context probe="$probe" --build-context trial="$trial" --build-context hatch="$hatch" \
    --build-context init="$cli/candidate" --build-context wipe="$cli/wipe" --build-context channel="$cli/channel" \
    --build-context family=families/slic3r --build-context scratch-guard=qualification/resources/probe \
    --build-context adapter="$dir" --output "type=local,dest=target/orca-adapter" \
    -f "$stage/Dockerfile" engines/orca
