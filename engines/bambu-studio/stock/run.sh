#!/bin/sh
# Replay a stock WASM dependency check, never a vendor or historical build.
set -eu
case "$#:${1:-}" in
    0:) target=artifacts; set -- symbol.txt object.sha256 archive.txt thread.txt ;;
    1:--cad) target=cad-artifacts; set -- cad.txt step.txt backup.txt ;;
    1:--contours) target=contour-artifacts; set -- contour.txt ;;
    1:--slice) target=slice-artifacts; set -- slice.txt ;;
    *) exit 2 ;;
esac
unset DOCKER_CONTEXT BUILDX_BUILDER
export DOCKER_HOST=unix:///var/run/docker.sock
arch=$(sh tools/ci/native-platform.sh)
here=engines/bambu-studio/stock
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
docker buildx build --platform "linux/$arch" --target "$target" \
    --build-context presets=engines/bambu-studio \
    --output "type=tar,dest=$work/evidence.tar" -f "$here/Dockerfile" "$here" >&2
tar -xOf "$work/evidence.tar" "$@"
