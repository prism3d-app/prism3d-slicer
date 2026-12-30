#!/bin/sh
# Opt-in experiment on a local Linux amd64 Docker builder. Never install AppRun.
set -eu
dir=engines/bambu-studio
stage=$(mktemp -d)
tag="bambu-proof:$(basename "$stage")"
trap '
    if test -s "$stage/image"; then docker image rm "$tag" >/dev/null; fi
    rm -rf "$stage"
' EXIT
trap 'exit 1' INT TERM
curl -fsSL --proto '=https' https://codeload.github.com/bambulab/BambuStudio/tar.gz/7aff212e8ab491fb29065973e65de5e5fe0918b8 -o "$stage/source.tgz"
curl -fsSL --proto '=https' https://github.com/bambulab/BambuStudio/releases/download/v02.09.02.65/BambuStudio_ubuntu24.04-v02.09.02.65-20261208142859.AppImage -o "$stage/b.AppImage"
cp "$dir"/binding.cpp "$dir"/*.py "$stage/"
docker buildx build --platform linux/amd64 --load --iidfile "$stage/image" -t "$tag" \
    --build-context family=families/slic3r -f "$dir/Dockerfile" "$stage"
bun "$dir/consumer.ts" "$(cat "$stage/image")"
