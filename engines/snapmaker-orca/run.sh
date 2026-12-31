#!/bin/sh
# Acquire public inputs, then repeat the fixed offline release experiment.
set -eu
if [ "$#" -ne 0 ]; then
    echo "usage: sh $0 (release control only; no arguments)" >&2
    exit 2
fi
cd "$(dirname "$0")/../.."
engine=engines/snapmaker-orca
stage=$(mktemp -d)
tag="snapmaker-reference:$(basename "$stage")"
trap '
    if test -s "$stage/image"; then docker image rm "$tag" >/dev/null; fi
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
python3 -B -m qualification.snapmaker.prepare "$stage"
cp qualification/snapmaker/capture.py qualification/snapmaker/diagnostics.py "$stage/"
acquire vendor.AppImage https://github.com/Snapmaker/OrcaSlicer/releases/download/v2.4.3/Snapmaker_Orca_Linux_ubuntu_V2.4.3_x86_64.AppImage
docker build --platform linux/amd64 --iidfile "$stage/image" -t "$tag" -f "$engine/Dockerfile" "$stage"
for run in 1 2; do
    docker run --rm --pull never --platform linux/amd64 --network none --read-only \
        --cap-drop ALL --security-opt no-new-privileges --user 65534:65534 \
        --cpus 2 --memory 2g --memory-swap 2g --pids-limit 128 \
        --ulimit core=0 --ulimit fsize=8388608 \
        --tmpfs /tmp:rw,nosuid,nodev,noexec,size=64m,mode=1777 \
        "$(cat "$stage/image")" > "$stage/$run.json"
    diff -u "$engine/native.json" "$stage/$run.json"
done
echo 'Snapmaker U1 release evidence reproduced twice (no-go)'
