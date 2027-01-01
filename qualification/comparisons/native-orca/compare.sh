#!/bin/sh
# One maintainer replay of a redistributable box. No caller paths or models.
set -eu
[ "$#" -eq 0 ] || exit 2
sh tools/ci/native-platform.sh amd64 >&2
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export TMPDIR="$work"
here=qualification/comparisons/native-orca
staged=$(sh "$here/run.sh" --stage)
image=$(jq -er '.appImage.url' "$staged/inputs.json")
source=$(jq -er '.source.url' "$staged/inputs.json")
image_bytes=$(jq -er '.appImage.bytes' "$staged/inputs.json")
# Acquisition is separate from execution. run.sh checks both archive digests
# and the release ELF before any native engine can start.
curl -q -fLsS --retry 2 --proto '=https' --connect-timeout 15 --max-time 180 \
    --max-filesize "$image_bytes" "$image" -o "$work/orca.AppImage"
curl -q -fLsS --retry 2 --proto '=https' --connect-timeout 15 --max-time 180 \
    --max-filesize 1073741824 "$source" -o "$work/orca.tar.gz"
native=$(sh "$here/run.sh" "$work/orca.AppImage" "$work/orca.tar.gz")
rm -f "$work/orca.AppImage" "$work/orca.tar.gz"
docker pull --platform linux/amd64 \
    mcr.microsoft.com/playwright@sha256:6e51ecafc37cbc4a35e851b5610767561f89e7f0de7d2e91032b74a24f854199 >&2
sh engines/orca-adapter/verify.sh --amd64 --compare-native "$native/capture.tar"
