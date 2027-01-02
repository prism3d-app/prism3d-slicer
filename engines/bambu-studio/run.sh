#!/bin/sh
# Release control only. The source archive supplies resources, not engine code.
set -eu
if [ "$#" -ne 0 ] && ! { [ "$#" -eq 2 ] && [ "$1" = --compare-sdk ]; }; then
    echo "usage: sh $0 (release control only; no arguments)" >&2
    exit 2
fi
dir=engines/bambu-studio
stage=$(mktemp -d)
tag="bambu-reference:$(basename "$stage")"
trap '
    if test -s "$stage/image"; then docker image rm "$tag" >/dev/null; fi
    rm -rf "$stage"
' EXIT
trap 'exit 1' INT TERM

# The Dockerfile verifies the bytes before unpacking, including cached inputs.
acquire() {
    if test -n "${BAMBU_INPUTS:-}"; then
        cp "$BAMBU_INPUTS/$1" "$stage/$1"
    else
        curl -fsSL --proto '=https' "$2" -o "$stage/$1"
    fi
}
acquire source.tgz https://codeload.github.com/bambulab/BambuStudio/tar.gz/7aff212e8ab491fb29065973e65de5e5fe0918b8
acquire b.AppImage https://github.com/bambulab/BambuStudio/releases/download/v02.09.02.65/BambuStudio_ubuntu24.04-v02.09.02.65-20261208142859.AppImage
cp "$dir/binding.cpp" "$dir/presets.py" "$dir/release.py" "$dir/evidence.py" "$stage/"
docker buildx build --platform linux/amd64 --target reference --load \
    --iidfile "$stage/image" -t "$tag" --build-context family=families/slic3r \
    -f "$dir/Dockerfile" "$stage"
if [ "$#" -eq 2 ]; then
    bun "$dir/consumer.ts" "$(cat "$stage/image")" "$2"
else
    bun "$dir/consumer.ts" "$(cat "$stage/image")"
fi
