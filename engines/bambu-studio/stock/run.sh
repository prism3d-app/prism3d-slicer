#!/bin/sh
# Compile the stock writer, not the historical native core or release CLI.
set -eu
[ "$#" -eq 0 ] || exit 2
unset DOCKER_CONTEXT BUILDX_BUILDER
export DOCKER_HOST=unix:///var/run/docker.sock
arch=$(sh tools/ci/native-platform.sh)
here=engines/bambu-studio/stock
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
docker buildx build --platform "linux/$arch" --target artifacts \
    --output "type=tar,dest=$work/evidence.tar" -f "$here/Dockerfile" "$here" >&2
tar -xOf "$work/evidence.tar" symbol.txt object.sha256 archive.txt thread.txt
