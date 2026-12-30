#!/bin/sh
# Acquire public inputs, then repeat the fixed offline release experiment.
set -eu
cd "$(dirname "$0")/../.."
engine=engines/snapmaker-orca
case "$*" in
    "") module=capture ;;
    --factory|--pipeline|--project) module=${1#--} ;;
    --wasm) module=project ;;
    *) echo "usage: $0 [--factory|--pipeline|--project|--wasm]" >&2; exit 2 ;;
esac
stage=$(mktemp -d)
tag="snapmaker-reference:$(basename "$stage")"
probe="snapmaker-factory:$(basename "$stage")"
browser="snapmaker-browser:$(basename "$stage")"
trap '
    if test -s "$stage/image"; then docker image rm "$tag" >/dev/null; fi
    if test -s "$stage/probe"; then docker image rm "$probe" >/dev/null; fi
    if test -s "$stage/browser"; then docker image rm "$browser" >/dev/null; fi
    rm -rf "$stage"
' EXIT
trap 'exit 1' INT TERM

acquire() {
    if test -n "${SNAPMAKER_INPUTS:-}"; then
        cp "$SNAPMAKER_INPUTS/$1" "$stage/$1"
    else
        curl -fsSL --proto '=https' "$2" -o "$stage/$1"
    fi
}
acquire snap.tgz https://codeload.github.com/Snapmaker/OrcaSlicer/tar.gz/4e2cec3ab81a332c18b27d05e69ddbc63438189a
acquire profiles.tgz https://codeload.github.com/Snapmaker/snapmaker-profiles/tar.gz/655b5b7f1711d1aa64d5fd00e061ba76514b0e4c
acquire vendor.AppImage https://github.com/Snapmaker/OrcaSlicer/releases/download/v2.4.3/Snapmaker_Orca_Linux_ubuntu_V2.4.3_x86_64.AppImage
python3 -B -m qualification.snapmaker.prepare "$stage"
cp qualification/snapmaker/capture.py qualification/snapmaker/factory.py \
    qualification/snapmaker/pipeline.py qualification/snapmaker/project.py "$engine/factory/pins.json" "$stage/"
docker build --platform linux/amd64 --iidfile "$stage/image" -t "$tag" -f "$engine/Dockerfile" "$stage"
input=/dev/null
if test "$module" != capture; then
    cp "$engine/factory/probe.cpp" "$engine/factory/build.sh" "$stage/"
    if test "$module" = factory; then
        cp "$engine/factory/CMakeLists.txt" "$stage/"
    else
        cp "$engine/pipeline/CMakeLists.txt" "$engine/pipeline/slice.cpp" "$engine/pipeline/project.cpp" "$stage/"
    fi
    docker build --target "$module" --platform linux/arm64 --iidfile "$stage/probe" \
        -t "$probe" -f "$engine/factory/Dockerfile" "$stage"
    input="$stage/settings.json"
    scratch=exec,size=1g
    if test "$module" = project; then scratch=noexec,size=64m; fi
    docker run --rm --pull never --platform linux/arm64 --network none --read-only \
        --cap-drop ALL --security-opt no-new-privileges --user 65534:65534 \
        --cpus 2 --memory 5g --memory-swap 5g --pids-limit 128 --ulimit core=0 \
        --tmpfs "/tmp:rw,nosuid,nodev,$scratch,mode=1777" \
        "$(cat "$stage/probe")" timeout -k 5 900 sh /probe/build.sh "$module" > "$input"
fi
for run in 1 2; do
    docker run -i --rm --pull never --platform linux/amd64 --network none --read-only \
        --cap-drop ALL --security-opt no-new-privileges --user 65534:65534 \
        --cpus 2 --memory 2g --memory-swap 2g --pids-limit 128 \
        --ulimit core=0 --ulimit fsize=8388608 \
        --tmpfs /tmp:rw,nosuid,nodev,noexec,size=64m,mode=1777 \
        "$(cat "$stage/image")" "qualification.snapmaker.$module" < "$input" > "$stage/$run.json"
    diff -u "$engine/native.json" "$stage/$run.json"
done
echo 'Snapmaker U1 release evidence reproduced twice (no-go)'
if test "${1:-}" = --wasm; then
    cp -R "$engine/wasm" "$stage/"
    mkdir "$stage/node_modules"
    cp -R node_modules/playwright-core "$stage/node_modules/"
    cat "$engine/factory/Dockerfile" "$engine/wasm/Dockerfile" > "$stage/Dockerfile"
    docker build --target browser --platform linux/arm64 --iidfile "$stage/browser" -t "$browser" "$stage"
    python3 -I -c '
import json, sys
project = json.load(sys.stdin)["project"]
print(json.dumps({k: project[k + ".contours.json"] for k in ("original", "moved")}))
' < "$input" > "$stage/contours.json"
    docker run -i --rm --pull never --platform linux/arm64 --network none --read-only \
        --cap-drop ALL --security-opt no-new-privileges --user pwuser \
        --cpus 1 --memory 1g --memory-swap 1g --pids-limit 128 --ulimit core=0 \
        --tmpfs /tmp:rw,nosuid,nodev,noexec,size=512m,mode=1777 \
        "$(cat "$stage/browser")" timeout -k 2 60 node browser.mjs < "$stage/contours.json"
fi
