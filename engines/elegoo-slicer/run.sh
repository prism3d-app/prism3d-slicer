#!/bin/sh
# Fetch only public, pinned inputs. No host files or network in a slice.
set -eu
if [ "$#" -ne 0 ]; then
    echo "usage: sh $0 (release control only; no arguments)" >&2
    exit 2
fi
cd "$(dirname "$0")"
stage=$(mktemp -d)
tag="elegoo-reference:$(basename "$stage")"
trap '
    if test -s "$stage/image"; then docker image rm "$tag" >/dev/null; fi
    rm -rf "$stage"
' EXIT
trap 'exit 1' INT TERM

curl -fsSL --proto '=https' https://codeload.github.com/elegooofficial/ElegooSlicer/tar.gz/3f1042e9e44c4ad10a721d7c9432c8fe15205202 -o "$stage/source.tar.gz"
curl -fsSL --proto '=https' https://github.com/elegooofficial/ElegooSlicer/releases/download/v1.5.3.5/ElegooSlicer_Linux_V1.5.3.5.AppImage -o "$stage/elegoo.AppImage"
cp fixtures.py capture.py release.sha256 profiles.sha256 "$stage/"
docker build --platform linux/amd64 --iidfile "$stage/image" -t "$tag" -f Dockerfile "$stage"
status=0
for target in ECC ECC2; do
    if docker run --rm --pull never --platform linux/amd64 --network none --read-only \
        --cap-drop ALL --security-opt no-new-privileges --user 65534:65534 \
        --cpus 2 --memory 2g --memory-swap 2g --pids-limit 128 --ulimit core=0 \
        --tmpfs /tmp:rw,nosuid,nodev,noexec,size=64m,mode=1777 \
        "$(cat "$stage/image")" timeout -k 5 90 python3 -B /capture.py "$target" \
        > "$stage/$target.json" && diff -u "$target.json" "$stage/$target.json"; then
        echo "$target reproduced"
    else
        echo "$target failed" >&2
        status=1
    fi
done
exit "$status"
