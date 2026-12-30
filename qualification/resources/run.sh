#!/bin/sh
# From the repository root. Only the build and driver acquisition need network.
set -eu

browsers=chromium
pins=
guard=6m
memory=4g
case "$#:${1-}" in
    0:) targets="browser browser-fine" ;;
    1:--probe) targets=diagnostic; pins=probe ;;
    1:--scale) targets=diagnostic; pins=probe; browsers="chromium firefox webkit" ;;
    1:--phases) targets=timed; pins=phases ;;
    1:--reuse) targets=reuse; pins=reuse ;;
    1:--full) targets=full; pins=full; guard=18m; memory=5g ;;
    1:--export) targets="trace compact"; pins="export"; guard=48m; memory=5g ;;
    1:--history) targets="history-control history"; pins=history; guard=48m; memory=5g ;;
    1:--paths-build) targets=paths; pins=history ;;
    1:--paths)
        targets="history paths"; pins=history; guard=48m; memory=5g
        if [ ! -s qualification/resources/paths/paths.sha256 ]; then
            echo 'Missing reviewed paths.sha256; --paths-build only proposes digests.' >&2
            exit 1
        fi
        ;;
    *) echo "Usage: $0 [--probe|--scale|--phases|--reuse|--full|--export|--history|--paths-build|--paths]" >&2; exit 2 ;;
esac
suite=${1-}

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
mkdir "$temp/proof/full"
cp qualification/resources/full/check.mjs "$temp/proof/full/"
mkdir "$temp/proof/export"
cp qualification/resources/export/check.mjs "$temp/proof/export/"
if [ "$suite" != --paths-build ]; then
    curl -fsSL https://registry.npmjs.org/playwright-core/-/playwright-core-1.66.1.tgz -o "$temp/driver.tgz"
    sha=94fe5e7c097e8185a29c0c58e7bc3d366af1f38286e714f1c0d90ca7ec328041555c72cb8d222856a46a5b40e02652dc4ddaf8a8e2a3ca2c8c6f7b4b1f124102
    (cd "$temp" && echo "$sha  driver.tgz" | shasum -a 512 -c - >&2)
    tar -xzf "$temp/driver.tgz" --strip-components=1 -C "$temp/proof/driver"
fi

build_probe() {
    stage=$1
    shift
    if [ "$pins" = history ] && [ "$stage" != long-oracle ]; then
        set -- "$@" --build-context records=qualification/resources/history
    fi
    if [ "$stage" = paths ]; then
        cat qualification/resources/paths/Dockerfile >> "$temp/Dockerfile"
        set -- "$@" --build-context junctions=qualification/resources/paths
    fi
    # Preserve failing RUN output (including builder errors) off the JSONL stream.
    docker buildx build --progress=plain --platform linux/arm64 --target "$stage" \
        --resource memory=4g --resource cpu-quota=200000 \
        --build-context probe=qualification/resources/probe --build-context family=families/slic3r \
        --build-context phases=qualification/resources/phases "$@" \
        -f "$temp/Dockerfile" --output "type=local,dest=$temp/proof/$stage" engines/orca >&2
}

if [ -n "$pins" ]; then
    # The core inherits -j8 from the frozen recipe, but all appended
    # diagnostics have a two-CPU, 4 GiB builder step. Keep the stock lock.
    awk '
        $0 == "RUN --network=none cmake --build build --target libslic3r -j8" {
            sub(/-j8$/, "-j2")
            changed++
        }
        { print }
        END { if (changed != 1) exit 1 }
    ' engines/orca/Dockerfile > "$temp/Dockerfile"
    cat qualification/resources/probe/Dockerfile \
        qualification/resources/phases/Dockerfile >> "$temp/Dockerfile"
fi
oracle=
case "$pins" in
    reuse) oracle=oracle; meshes=--reuse ;;
    full|export|history) oracle=long-oracle; meshes=--full ;;
esac
if [ -n "$oracle" ]; then
    cat qualification/resources/reuse/Dockerfile >> "$temp/Dockerfile"
    if [ "$oracle" = long-oracle ]; then
        cat qualification/resources/full/Dockerfile >> "$temp/Dockerfile"
    fi
    if [ "$suite" != --paths-build ]; then
        mkdir "$temp/meshes"
        node qualification/resources/reuse/fixtures.mjs "$temp/meshes" "$meshes"
        build_probe "$oracle" --build-context experiment=qualification/resources/reuse \
            --build-context long=qualification/resources/full \
            --build-context meshes="$temp/meshes"
        if [ "$oracle" != oracle ]; then mv "$temp/proof/$oracle" "$temp/proof/oracle"; fi
        python3 -B engines/orca/native/verify.py "$temp/proof/oracle"
    fi
    if [ "$pins" = export ] || [ "$pins" = history ]; then
        cat qualification/resources/export/Dockerfile >> "$temp/Dockerfile"
    fi
    if [ "$pins" = history ]; then
        cat qualification/resources/history/Dockerfile >> "$temp/Dockerfile"
    fi
fi

for target in $targets; do
    if [ -n "$pins" ]; then
        if [ -n "$oracle" ]; then
            build_probe "$target" --build-context experiment=qualification/resources/reuse \
                --build-context long=qualification/resources/full \
                --build-context memory=qualification/resources/export \
                --build-context region=tools/ci/compare_orca_u1_candidate \
                --build-context hatch=tools/ci/compare_orca_u1_crosshatch
        else
            build_probe "$target"
        fi
        if [ "$target" = paths ]; then
            (cd "$temp/proof/paths" && shasum -a 256 browser.mjs browser.wasm) > "$temp/proposed"
            if [ "$suite" = --paths-build ]; then
                cat "$temp/proposed"
                exit 0
            fi
            cmp qualification/resources/paths/paths.sha256 "$temp/proposed"
            if cmp -s "$temp/proof/history/browser.wasm" "$temp/proof/paths/browser.wasm"; then
                echo 'Expected distinct history and paths workers.' >&2
                exit 1
            fi
            continue
        fi
        cp "qualification/resources/$pins/$target.sha256" "$temp/proof/$target/"
    else
        docker buildx build --quiet --platform linux/arm64 --target "$target" \
            --output "type=local,dest=$temp/proof/$target" engines/orca >&2
        cp "engines/orca/$target.sha256" "$temp/proof/$target/"
    fi
    (cd "$temp/proof/$target" && shasum -a 256 -c "$target.sha256" >&2)
done

replay() {
    arm=${1-}
    docker run --rm --init --network none --read-only --user pwuser \
        --cpus=2 --memory="$memory" --memory-swap="$memory" --pids-limit=512 \
        --cap-drop ALL --security-opt=no-new-privileges --tmpfs /tmp -e HOME=/tmp \
        -v "$temp/proof:/proof:ro" -w /proof "$image" \
        timeout -k 5s "$guard" node replay.mjs "$target" "$browser" "$suite" "$arm"
}

# Independent cgroup peaks. Collect other combinations even on failure.
status=0
if [ "$suite" = --paths ]; then
    browser=chromium
    for target in $targets; do
        replay default > "$temp/$target.jsonl" || status=1
        cat "$temp/$target.jsonl"
    done
    # A failed Docker command must never be masked by successful log parsing.
    [ "$status" = 0 ] || exit "$status"
    node qualification/resources/paths/compare.mjs "$temp/history.jsonl" "$temp/paths.jsonl"
    exit 0
fi

arms=default
if [ "$suite" = --full ]; then arms="off on"; fi
for target in $targets; do
    for browser in $browsers; do
        for mode in $arms; do
            replay "$mode" || {
                echo "$target/$browser/$mode: replay failed (container exit $?)" >&2
                status=1
            }
        done
    done
done
exit "$status"
