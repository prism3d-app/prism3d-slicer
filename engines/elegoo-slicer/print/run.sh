#!/bin/sh
# Build the ARM64 relocatable object only. No AppImage, release runner or loader.
set -eu
[ "$#" -eq 0 ] || exit 2
cd "$(dirname "$0")/.."
stage=$(mktemp -d)
tag="elegoo-print:$(basename "$stage")"
trap '
    if test -s "$stage/image"; then docker image rm "$tag" >/dev/null; fi
    rm -rf "$stage"
' EXIT
trap 'exit 1' INT TERM

curl -fsSL --proto '=https' https://codeload.github.com/elegooofficial/ElegooSlicer/tar.gz/3f1042e9e44c4ad10a721d7c9432c8fe15205202 -o "$stage/source.tar.gz"
cp fixtures.py ECC.json "$stage/"
mkdir "$stage/print"
cp print/CMakeLists.txt print/carbon.cpp print/build.py print/backup.py \
    print/abi.py print/filters.py print/geometry.py print/extrusion.py print/measure.py \
    print/backup.cpp print/refuse.hpp print/guard_test.cpp "$stage/print/"
docker build --target print-build --platform linux/arm64 --iidfile "$stage/image" \
    -t "$tag" -f factory/Dockerfile "$stage"
docker run --rm --pull never --platform linux/arm64 --network none --read-only \
    --cap-drop ALL --security-opt no-new-privileges --user 65534:65534 \
    --cpus 1 --memory 4g --memory-swap 4g --pids-limit 128 --ulimit core=0 \
    --tmpfs /tmp:rw,nosuid,nodev,exec,size=1g,mode=1777 \
    "$(cat "$stage/image")" timeout -k 5 1200 python3 -B /print/build.py
