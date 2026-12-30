#!/bin/sh
# Fetch only public, pinned inputs. No host files or network in a slice.
set -eu
cd "$(dirname "$0")"
case "$*" in
    "") script=capture.py ;;
    --factory|--walls|--paths) script=check.py ;;
    *) echo "usage: $0 [--factory|--walls|--paths]" >&2; exit 2 ;;
esac
stage=$(mktemp -d)
tag="elegoo-reference:$(basename "$stage")"
probe="elegoo-factory:$(basename "$stage")"
trap '
    if test -s "$stage/image"; then docker image rm "$tag" >/dev/null; fi
    if test -s "$stage/probe"; then docker image rm "$probe" >/dev/null; fi
    rm -rf "$stage"
' EXIT
trap 'exit 1' INT TERM

curl -fsSL --proto '=https' https://codeload.github.com/elegooofficial/ElegooSlicer/tar.gz/3f1042e9e44c4ad10a721d7c9432c8fe15205202 -o "$stage/source.tar.gz"
curl -fsSL --proto '=https' https://github.com/elegooofficial/ElegooSlicer/releases/download/v1.5.3.5/ElegooSlicer_Linux_V1.5.3.5.AppImage -o "$stage/elegoo.AppImage"
cp fixtures.py capture.py release.sha256 profiles.sha256 factory/check.py factory/resolution.py \
    factory/departure.py factory/schedule.py factory/spiral.py factory/pins.json "$stage/"
docker build --platform linux/amd64 --iidfile "$stage/image" -t "$tag" -f Dockerfile "$stage"
input=/dev/null
if test "$script" = check.py; then
    cp factory/CMakeLists.txt factory/probe.cpp factory/build.sh \
        factory/geometry.cmake factory/geometry.cpp factory/paths.cmake \
        factory/paths.cpp factory/paths.hpp ECC.json ECC2.json "$stage/"
    docker build --platform linux/arm64 --iidfile "$stage/probe" -t "$probe" -f factory/Dockerfile "$stage"
    input="$stage/settings.json"
    docker run --rm --pull never --platform linux/arm64 --network none --read-only \
        --cap-drop ALL --security-opt no-new-privileges --user 65534:65534 \
        --cpus 1 --memory 4g --memory-swap 4g --pids-limit 128 --ulimit core=0 \
        --tmpfs /tmp:rw,nosuid,nodev,exec,size=1g,mode=1777 \
        "$(cat "$stage/probe")" timeout -k 5 900 sh /probe/build.sh "$1" > "$input"
fi
status=0
for target in ECC ECC2; do
    if docker run -i --rm --pull never --platform linux/amd64 --network none --read-only \
        --cap-drop ALL --security-opt no-new-privileges --user 65534:65534 \
        --cpus 2 --memory 2g --memory-swap 2g --pids-limit 128 --ulimit core=0 \
        --tmpfs /tmp:rw,nosuid,nodev,noexec,size=64m,mode=1777 \
        "$(cat "$stage/image")" timeout -k 5 90 python3 -B "/$script" "$target" "$@" \
        < "$input" > "$stage/$target.json" && diff -u "$target.json" "$stage/$target.json"; then
        echo "$target reproduced"
    else
        echo "$target failed" >&2
        status=1
    fi
done
exit "$status"
