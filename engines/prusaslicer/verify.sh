#!/bin/sh
# Run from the repository root. Only verified public inputs enter this build.
set -eu
dir=engines/prusaslicer
tmp=$(mktemp -d)
image="prism3d-prusa-check:$(basename "$tmp" | tr '[:upper:]' '[:lower:]')"
cleanup() {
    if [ -f "$id" ]; then docker image rm "$image" || :; fi
    if [ -f "$tmp/browser.id" ]; then docker image rm "$image-browser" || :; fi
    rm -rf "$tmp"
}
id="$tmp/image.id"
trap cleanup EXIT
mode=${1-}
browser=
arch=arm64
identities=false
case "$#:${1-}" in
    0:) target=native ;;
    1:--config-build) target=config-digest ;;
    1:--config-wasm-build) target=config-wasm-digest ;;
    1:--stock-plan-build) target=stock-plan-digest ;;
    1:--amd64-stock-build|1:--arm64-stock-build)
        target=stock-plan-digest
        identities=true
        requested=${mode#--}
        arch=$(sh tools/ci/native-platform.sh "${requested%-stock-build}")
        ;;
    1:--export-link) target=export-link ;;
    1:--config|1:--snapshot|1:--config-wasm|1:--stock-plan)
        target=config-replay
        if [ "$mode" = --config-wasm ] || [ "$mode" = --stock-plan ]; then
            browser='browser-config'
            if [ ! -s "$dir/config/config.sha256" ] || [ ! -s "$dir/config/snapshots.json" ]; then
                echo 'Missing reviewed configuration WASM or snapshot pins.' >&2
                exit 1
            fi
        fi
        if [ "$mode" = --stock-plan ]; then
            target='stock-replay'
            browser='browser-stock'
            arch=$(sh tools/ci/native-platform.sh)
            if [ ! -s "$dir/stock/plan-stock.sha256" ]; then
                echo 'Missing reviewed stock WASM planner; --stock-plan-build only proposes digests.' >&2
                exit 1
            fi
        fi
        ;;
    1:--wasm) target=fixtures; browser=browser ;;
    1:--optimized-build) target=optimized-digest ;;
    1:--compiler-build) target=compiler-digest ;;
    1:--surface-build) target=surface-digest ;;
    1:--pattern-build) target=pattern-digest ;;
    1:--singleton-build) target=singleton-digest ;;
    1:--surface|1:--pattern|1:--singleton)
        variant=${1#--}
        browser="browser-$variant"
        target="$variant-fixtures"
        if [ "$variant" = singleton ]; then
            # Same native controls and observers; only the browser adds a run.
            target='pattern-fixtures'
            if [ ! -s "$dir/wasm/plan-singleton.sha256" ]; then
                echo 'Missing reviewed plan-singleton.sha256; --singleton-build only proposes a digest.' >&2
                exit 1
            fi
        fi
        if [ "$target" = pattern-fixtures ] && [ ! -s "$dir/wasm/pattern.sha256" ]; then
            echo 'Missing reviewed pattern.sha256; --pattern-build only proposes digests.' >&2
            exit 1
        fi
        if [ ! -s "$dir/wasm/surface.sha256" ]; then
            echo 'Missing reviewed surface.sha256; --surface-build only proposes digests.' >&2
            exit 1
        fi
        ;;
    1:--optimized|1:--compiler)
        target=fixtures
        variant=${1#--}
        browser="browser-$variant"
        if [ ! -s "$dir/wasm/plan-$variant.sha256" ]; then
            echo "Missing reviewed plan-$variant.sha256; --$variant-build only proposes a digest." >&2
            exit 1
        fi
        ;;
    *) echo "usage: sh $dir/verify.sh [--config-build|--config|--snapshot|--config-wasm-build|--config-wasm|--stock-plan-build|--arm64-stock-build|--amd64-stock-build|--stock-plan|--export-link|--wasm|--optimized-build|--optimized|--compiler-build|--compiler|--surface-build|--surface|--pattern-build|--pattern|--singleton-build|--singleton]" >&2; exit 2 ;;
esac

# Select the three native locks as a unit. The browser snapshot still names
# the original producer of the pinned settings, not today's comparison host.
candidate=$dir/candidate.sha256
observer=$dir/config/config-reference.sha256
planner=$dir/stock/stock-reference.sha256
if [ "$arch" = amd64 ]; then
    candidate=$dir/stock/amd64/candidate.sha256
    observer=$dir/stock/amd64/config-reference.sha256
    planner=$dir/stock/amd64/stock-reference.sha256
fi
if [ "$target" = config-replay ] && [ ! -s "$observer" ]; then
    echo 'Missing reviewed config-reference.sha256; --config-build only proposes a digest.' >&2
    exit 1
fi
if [ "$target" = stock-replay ] || [ "$identities" = true ]; then
    for lock in "$candidate" "$observer" "$planner"; do
        [ -s "$lock" ] || { echo "Missing native $arch lock: $lock" >&2; exit 1; }
    done
fi

fetch() {
    curl -fLsS --proto '=https' "$1" -o "$tmp/$2"
}

stock_identities() {
    cat "$dir/stock/Dockerfile" >> "$tmp/Dockerfile"
    export BUILDKIT_PROGRESS=plain
    docker build --no-cache --platform "linux/$arch" --target stock-native-identities \
        --output "type=local,dest=$tmp/native" "$tmp" >&2
    native=$tmp/native/native.sha256
    cat "$candidate" "$observer" "$planner" > "$tmp/expected-native.sha256"
    diff -u "$tmp/expected-native.sha256" "$native" >&2
    docker build --no-cache --platform "linux/$arch" --target stock-wasm-identities \
        --build-arg PLANNER_CXX_OPT=-O2 --output "type=local,dest=$tmp/modules" "$tmp" >&2
    wasm=$tmp/modules/wasm.sha256
    cat "$dir/wasm/plan-compiler.sha256" "$dir/config/config.sha256" \
        "$dir/wasm/plan-singleton.sha256" "$dir/stock/plan-stock.sha256" > "$tmp/locked.sha256"
    diff -u "$tmp/locked.sha256" "$wasm" >&2
    cat "$native" "$wasm"
}

fetch https://codeload.github.com/prusa3d/PrusaSlicer/tar.gz/9d6d12461f0ac466fa3f923a266a6ba818ef464a source.tgz
fetch https://deb.debian.org/debian/pool/main/s/slic3r-prusa/slic3r-prusa_2.9.8+dfsg-1.debian.tar.xz packaging.tar.xz
fetch https://codeload.github.com/atomicobject/heatshrink/zip/refs/tags/v0.4.1 heatshrink.zip
fetch https://codeload.github.com/prusa3d/libbgcode/zip/167c8e19a26e74de42bbb3622480ee04a9420394 bgcode.zip
fetch https://codeload.github.com/fltk/nanosvg/zip/abcd277ea45e9098bed752cf9c6875b533c0892f nanosvg.zip

if [ "$identities" = true ]; then
    python3 -B "$dir/profiles.py" "$tmp/source.tgz" >&2
else
    python3 -B "$dir/profiles.py" "$tmp/source.tgz"
fi
cp "$dir"/Dockerfile "$candidate" "$dir/inputs.sha256" "$dir"/output.patch "$dir"/*.hpp "$dir"/check.cpp "$tmp/"
mkdir -p "$tmp/families/slic3r"
cp families/slic3r/*.hpp "$tmp/families/slic3r/"
if [ "$target" = config-digest ] || [ "$target" = config-replay ] || [ "$target" = stock-plan-digest ] || [ "$target" = stock-replay ]; then
    cp "$dir/build-reference.sh" "$tmp/"
    mkdir "$tmp/config"
    cp "$dir/config/observer.cpp" "$dir/config/options.hpp" "$dir/config/record.hpp" "$tmp/config/"
    if [ "$target" = config-digest ]; then
        docker build --platform linux/arm64 --target "$target" \
            --output "type=local,dest=$tmp/proposal" "$tmp"
        cat "$tmp/proposal/proposed.sha256"
        exit 0
    fi
    cp "$observer" "$tmp/"
    if [ "$identities" = false ]; then cp "$dir/config/run.sh" "$tmp/"; fi
    if [ -n "$browser" ]; then
        cp "$dir/config/config.sha256" "$dir/config/measurements.json" "$dir/config/snapshots.json" \
            "$dir/config/browser.mjs" "$dir/config/worker.mjs" "$dir/config/verify.mjs" "$tmp/config/"
    fi
fi
if [ -n "$browser" ] || [ "${target%-digest}" != "$target" ] || [ "$target" = export-link ]; then
    if [ "$target" = stock-plan-digest ] || [ "$target" = stock-replay ] || [ "$target" = export-link ]; then
        mkdir -p "$tmp/config"
        mkdir "$tmp/stock"
        cp "$dir/stock/fixture.hpp" "$dir/stock/reference.cpp" "$dir/stock/wasm.hpp" "$tmp/stock/"
        cp "$dir/config/config.sha256" "$tmp/config/"
        if [ "$target" = stock-replay ]; then
            cp "$planner" "$dir/stock/plan-stock.sha256" "$dir/stock/run.sh" "$dir/stock/compare.mjs" "$tmp/stock/"
        fi
    fi
    case "$target" in
        config-wasm-digest|config-replay|stock-replay|stock-plan-digest|export-link)
            mkdir -p "$tmp/config"
            cp "$dir/config/module.cpp" "$dir/config/options.hpp" "$dir/config/reader.hpp" "$dir/config/record.hpp" "$tmp/config/"
            ;;
    esac
    fetch https://github.com/madler/zlib/releases/download/v1.3.1/zlib131.zip zlib.zip
    fetch https://github.com/qhull/qhull/archive/v8.0.2.zip qhull.zip
    mkdir "$tmp/wasm"
    cp "$dir"/wasm/*.cpp "$dir"/wasm/*.hpp "$dir"/wasm/*.mjs "$dir"/wasm/*.sha256 "$dir"/wasm/*.sh "$tmp/wasm/"
    cat "$dir/wasm/Dockerfile" >> "$tmp/Dockerfile"
    if [ "$identities" = true ]; then
        stock_identities
        exit 0
    fi
    if [ "$target" = export-link ]; then
        cp "$dir/stock/plan-stock.sha256" "$tmp/stock/"
        cp "$dir/wasm/export_link.py" "$tmp/wasm/"
        docker build --platform linux/arm64 --target export-link-report --build-arg PLANNER_CXX_OPT=-O2 \
            --output "type=local,dest=$tmp/report" "$tmp"
        cat "$tmp/report/export-link.txt"
        exit 0
    fi
    # Build the same C++ objects for a proposal and its pinned replay.
    case "$1" in
        --compiler-build|--compiler|--surface-build|--surface|--pattern-build|--pattern|--singleton-build|--singleton|--config-wasm-build|--config-wasm|--stock-plan-build|--stock-plan)
            set -- --build-arg PLANNER_CXX_OPT=-O2 ;;
        *) set -- ;;
    esac
    if [ "$target" = surface-digest ] || [ "$target" = pattern-digest ] || [ "$target" = stock-plan-digest ]; then
        # Keep the native and cross compiles sequential. Export no binaries
        # and print the proposed pair only after both baseline checks pass.
        pair=${target%-digest}
        docker build --platform linux/arm64 --target "$pair-native-digest" \
            --output "type=local,dest=$tmp/native" "$tmp"
        docker build --platform linux/arm64 --target "$pair-wasm-digest" "$@" \
            --output "type=local,dest=$tmp/wasm-proposal" "$tmp"
        cat "$tmp/native/proposed.sha256" "$tmp/wasm-proposal/proposed.sha256"
        exit 0
    fi
    if [ "$target" = optimized-digest ] || [ "$target" = compiler-digest ] || [ "$target" = singleton-digest ] || [ "$target" = config-wasm-digest ]; then
        docker build --platform linux/arm64 --target "$target" "$@" \
            --output "type=local,dest=$tmp/proposal" "$tmp"
        cat "$tmp/proposal/proposed.sha256"
        exit 0
    fi
    mkdir "$tmp/node_modules"
    cp -R node_modules/playwright node_modules/playwright-core "$tmp/node_modules/"
    docker build --platform "linux/$arch" --target "$browser" "$@" --iidfile "$tmp/browser.id" -t "$image-browser" "$tmp"
fi
docker build --platform "linux/$arch" --target "$target" --iidfile "$id" -t "$image" "$tmp"
native() {
    docker run --rm --platform "linux/$arch" --network none --read-only --tmpfs /tmp:rw,noexec,nosuid,nodev,size=32m \
        --user 65534:65534 --cap-drop ALL --security-opt no-new-privileges \
        --memory 1g --cpus 1 --pids-limit 32 "$@" "$(cat "$id")"
}
run_browser() {
    docker run -i --rm --platform "linux/$arch" --network none --read-only --tmpfs /tmp:rw,noexec,nosuid,nodev,size=512m \
        --user pwuser --cap-drop ALL --security-opt no-new-privileges -e "EXPECTED_ARCH=$arch" \
        --memory 1g --cpus 1 --pids-limit 128 "$(cat "$tmp/browser.id")"
}
if [ "$target" = native ]; then
    native
elif [ "$target" = config-replay ] || [ "$target" = stock-replay ]; then
    # Independent processes and tmpfs mounts. No daemon logs of the streams.
    if [ "$target" = stock-replay ]; then
        echo "Native stock comparison: linux/$arch" >&2
    fi
    native --log-driver none > "$tmp/first.configs"
    native --log-driver none > "$tmp/second.configs"
    if [ -n "$browser" ]; then
        python3 -B -m engines.prusaslicer.config.snapshot "$tmp/source.tgz" \
            "$tmp/first.configs" "$tmp/second.configs" --browser
        if [ "$target" = stock-replay ]; then
            native --log-driver none --entrypoint /stock.sh >> "$tmp/transfer"
        fi
        run_browser < "$tmp/transfer"
    elif [ "$mode" = --snapshot ]; then
        python3 -B -m engines.prusaslicer.config.snapshot "$tmp/source.tgz" "$tmp/first.configs" "$tmp/second.configs"
    else
        python3 -B -m engines.prusaslicer.config.replay "$tmp/first.configs" "$tmp/second.configs"
    fi
else
    # Don't let a consumer's exit code mask a failed native run.
    native > "$tmp/fixtures.tar"
    run_browser < "$tmp/fixtures.tar"
fi
