#!/bin/sh
# Opt-in local experiment. The ARM64 core alone never needs the AppImage.
set -eu
case "$#:${1:-}" in
    0:|1:--core|1:--compare) ;;
    *) echo "usage: sh $0 [--core|--compare]" >&2; exit 2 ;;
esac
dir=engines/bambu-studio
stage=$(mktemp -d)
tag="bambu-proof:$(basename "$stage")"
cleanup() {
    for target in factory comparison reference core; do
        if test -s "$stage/$target.id"; then docker image rm "$tag-$target" >/dev/null; fi
    done
    rm -rf "$stage"
}
trap cleanup EXIT
trap 'exit 1' INT TERM

replay() {
    docker buildx build --platform linux/amd64 --target "$1" --load \
        --iidfile "$stage/$1.id" -t "$tag-$1" --build-context family=families/slic3r \
        -f "$dir/Dockerfile" "$stage"
    bun "$dir/consumer.ts" "$(cat "$stage/$1.id")" "$1"
}

# Both Dockerfiles verify the bytes before unpacking, including cached inputs.
acquire() {
    if test -n "${BAMBU_INPUTS:-}"; then
        cp "$BAMBU_INPUTS/$1" "$stage/$1"
    else
        curl -fsSL --proto '=https' "$2" -o "$stage/$1"
    fi
}
acquire source.tgz https://codeload.github.com/bambulab/BambuStudio/tar.gz/7aff212e8ab491fb29065973e65de5e5fe0918b8
if test "$#" -gt 0; then
    mkdir "$stage/core"
    cp "$dir"/core/*.cpp "$dir"/core/CMakeLists.txt "$dir"/core/*.py \
        "$dir"/core/observer.hpp "$dir"/core/observer.cmake "$stage/core/"
    cp "$dir/evidence.py" "$stage/"
    docker buildx build --platform linux/arm64 --load --iidfile "$stage/core.id" \
        -t "$tag-core" -f "$dir/core/Dockerfile" "$stage"
    docker run --rm -i --pull never --platform linux/arm64 --network none --read-only \
        --user 65534:65534 --cap-drop ALL --security-opt no-new-privileges \
        --cpus 1 --memory 3200m --memory-swap 3200m --pids-limit 128 --ulimit core=0 \
        --tmpfs /tmp:rw,nosuid,nodev,exec,size=1g,mode=1777 \
        "$(cat "$stage/core.id")" timeout -k 2 1200 sh -s -- "$1" \
        < "$dir/core/build.sh" > "$stage/factory.json"
    if test "$1" = --core; then exit 0; fi
fi

acquire b.AppImage https://github.com/bambulab/BambuStudio/releases/download/v02.09.02.65/BambuStudio_ubuntu24.04-v02.09.02.65-20261208142859.AppImage
cp "$dir"/binding.cpp "$dir"/*.py "$stage/"
if test "$#" = 0; then
    replay reference
else
    replay comparison
    replay factory
fi
