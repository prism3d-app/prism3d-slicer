#!/bin/sh
# Run from the repository root. Only verified public inputs enter this build.
set -eu
dir=engines/prusaslicer
tmp=$(mktemp -d)
image="prism3d-prusa-check:$(basename "$tmp" | tr '[:upper:]' '[:lower:]')"
cleanup() {
    if [ -f "$id" ]; then docker image rm "$image"; fi
    rm -rf "$tmp"
}
id="$tmp/image.id"
trap cleanup EXIT

fetch() {
    curl -fLsS --proto '=https' "$1" -o "$tmp/$2"
}
fetch https://codeload.github.com/prusa3d/PrusaSlicer/tar.gz/9d6d12461f0ac466fa3f923a266a6ba818ef464a source.tgz
fetch https://deb.debian.org/debian/pool/main/s/slic3r-prusa/slic3r-prusa_2.9.8+dfsg-1.debian.tar.xz packaging.tar.xz
fetch https://codeload.github.com/atomicobject/heatshrink/zip/refs/tags/v0.4.1 heatshrink.zip
fetch https://codeload.github.com/prusa3d/libbgcode/zip/167c8e19a26e74de42bbb3622480ee04a9420394 bgcode.zip
fetch https://codeload.github.com/fltk/nanosvg/zip/abcd277ea45e9098bed752cf9c6875b533c0892f nanosvg.zip

python3 -B "$dir/profiles.py" "$tmp/source.tgz"
cp "$dir"/Dockerfile "$dir"/*.sha256 "$dir"/output.patch "$dir"/*.hpp "$dir"/check.cpp "$tmp/"
mkdir -p "$tmp/families/slic3r"
cp families/slic3r/*.hpp "$tmp/families/slic3r/"
docker build --platform linux/arm64 --iidfile "$id" -t "$image" "$tmp"
docker run --rm --network none --read-only --tmpfs /tmp:rw,noexec,nosuid,nodev,size=32m \
    --user 65534:65534 --cap-drop ALL --security-opt no-new-privileges \
    --memory 1g --cpus 1 --pids-limit 32 "$(cat "$id")"
