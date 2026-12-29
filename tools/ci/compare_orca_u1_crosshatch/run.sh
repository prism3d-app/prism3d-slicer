#!/bin/sh
# Run from the repository root after the frozen Bun install.
set -eu
case "$(docker info --format '{{.Architecture}}')" in
    aarch64|arm64) ;;
    *) echo 'Use native ARM64 Docker.' >&2; exit 1 ;;
esac
test -f node_modules/playwright-core/package.json
probe=tools/ci/compare_orca_u1_trace
trial=tools/ci/compare_orca_u1_candidate
hatch=tools/ci/compare_orca_u1_crosshatch
mkdir -p target
out=$(mktemp -d "$PWD/target/u1-hatch.XXXXXX")
echo "Local evidence: $out"
cat engines/orca/Dockerfile "$probe/Dockerfile.append" "$trial/Dockerfile.append" "$hatch/Dockerfile.append" |
    docker buildx build --platform linux/arm64 --target hatch-evidence -f - \
        --build-context probe="$probe" --build-context trial="$trial" --build-context hatch="$hatch" \
        --output "type=local,dest=$out" engines/orca
python3 -B engines/orca/native/verify.py "$out/native"
(cd "$out/stock" && shasum -a 256 -c -) < engines/orca/browser.sha256
(cd "$out/candidate" && shasum -a 256 -c -) < "$trial/candidate.sha256"
(cd "$out" && shasum -a 256 -c -) < "$trial/controls.sha256"
(cd "$out" && shasum -a 256 -c -) < "$hatch/workers.sha256"

browser() {
    docker run --rm --pull never --network none --read-only -u pwuser \
        --tmpfs /tmp:rw,size=512m --memory=2g --cpus=2 --cap-drop ALL \
        --security-opt=no-new-privileges -v "$PWD/node_modules/playwright-core:/node_modules/playwright-core:ro" \
        -v "$out:/input:ro" -v "$PWD/$probe:/probe:ro" -w /input "$@" \
        mcr.microsoft.com/playwright@sha256:6e51ecafc37cbc4a35e851b5610767561f89e7f0de7d2e91032b74a24f854199 \
        timeout 270 node /probe/browser.cjs --candidate
}

# Keep the original refusal mandatory, then reuse the same runner and meshes
# with the crosshatch trace and the new candidate in the corresponding slots.
browser > "$out/browser.json"
U1_CANDIDATE="$out" python3 -B -m unittest -v tools.ci.compare_orca_u1_candidate.evidence
browser -v "$out/traced:/input/instrumented:ro" -v "$out/ties:/input/candidate:ro" > "$out/hatch.json"
U1_HATCH="$out" python3 -B -m unittest -v tools.ci.compare_orca_u1_crosshatch.evidence
