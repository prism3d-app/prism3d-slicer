#!/bin/sh
# From the repository root. Only the build and driver acquisition need network.
set -eu

browsers=chromium
pins=
case "$#:${1-}" in
    0:) targets="browser browser-fine" ;;
    1:--probe) targets=diagnostic; pins=probe ;;
    1:--scale) targets=diagnostic; pins=probe; browsers="chromium firefox webkit" ;;
    1:--phases) targets=timed; pins=phases ;;
    1:--reuse) targets=reuse; pins=reuse ;;
    *) echo "Usage: $0 [--probe|--scale|--phases|--reuse]" >&2; exit 2 ;;
esac

image=mcr.microsoft.com/playwright@sha256:6e51ecafc37cbc4a35e851b5610767561f89e7f0de7d2e91032b74a24f854199
case "$(docker info --format '{{.Architecture}}')" in
    aarch64|arm64) ;;
    *) echo 'Unsupported environment: this replay requires native ARM64 Docker.' >&2; exit 1 ;;
esac

temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
mkdir -p "$temp/proof/driver" "$temp/proof/probe" "$temp/proof/phases" "$temp/proof/reuse"
cp qualification/resources/*.mjs "$temp/proof/"
cp qualification/resources/probe/*.mjs "$temp/proof/probe/"
cp qualification/resources/phases/*.mjs "$temp/proof/phases/"
cp qualification/resources/reuse/check.mjs "$temp/proof/reuse/"
curl -fsSL https://registry.npmjs.org/playwright-core/-/playwright-core-1.66.1.tgz -o "$temp/driver.tgz"
sha=94fe5e7c097e8185a29c0c58e7bc3d366af1f38286e714f1c0d90ca7ec328041555c72cb8d222856a46a5b40e02652dc4ddaf8a8e2a3ca2c8c6f7b4b1f124102
(cd "$temp" && echo "$sha  driver.tgz" | shasum -a 512 -c - >&2)
tar -xzf "$temp/driver.tgz" --strip-components=1 -C "$temp/proof/driver"

build_probe() {
    stage=$1
    shift
    docker buildx build --quiet --platform linux/arm64 --target "$stage" \
        --build-context probe=qualification/resources/probe --build-context family=families/slic3r \
        --build-context phases=qualification/resources/phases "$@" \
        -f "$temp/Dockerfile" --output "type=local,dest=$temp/proof/$stage" engines/orca >&2
}

for target in $targets; do
    if [ -n "$pins" ]; then
        cat engines/orca/Dockerfile qualification/resources/probe/Dockerfile \
            qualification/resources/phases/Dockerfile > "$temp/Dockerfile"
        if [ "$target" = reuse ]; then
            mkdir "$temp/meshes"
            node qualification/resources/reuse/fixtures.mjs "$temp/meshes"
            cat qualification/resources/reuse/Dockerfile >> "$temp/Dockerfile"
            build_probe oracle --build-context experiment=qualification/resources/reuse \
                --build-context meshes="$temp/meshes"
            python3 -B engines/orca/native/verify.py "$temp/proof/oracle"
            build_probe reuse --build-context experiment=qualification/resources/reuse \
                --build-context region=tools/ci/compare_orca_u1_candidate \
                --build-context hatch=tools/ci/compare_orca_u1_crosshatch
        else
            build_probe "$target"
        fi
        cp "qualification/resources/$pins/$target.sha256" "$temp/proof/$target/"
    else
        docker buildx build --quiet --platform linux/arm64 --target "$target" \
            --output "type=local,dest=$temp/proof/$target" engines/orca >&2
        cp "engines/orca/$target.sha256" "$temp/proof/$target/"
    fi
    (cd "$temp/proof/$target" && shasum -a 256 -c "$target.sha256" >&2)
done

suite=${1-}
replay() {
    if [ "$suite" = --scale ] || [ "$suite" = --phases ] || [ "$suite" = --reuse ]; then
        set -- --cpus=2 --memory=4g --memory-swap=4g --pids-limit=512
    fi
    docker run --rm --init --network none --read-only --user pwuser \
        "$@" \
        --cap-drop ALL --security-opt=no-new-privileges --tmpfs /tmp -e HOME=/tmp \
        -v "$temp/proof:/proof:ro" -w /proof "$image" \
        timeout -k 5s 6m node replay.mjs "$target" "$browser" "$suite"
}

# Independent cgroup peaks. Collect other combinations even on failure.
status=0
for target in $targets; do
    for browser in $browsers; do
        replay || {
            echo "$target/$browser: replay failed (container exit $?)" >&2
            status=1
        }
    done
done
exit "$status"
