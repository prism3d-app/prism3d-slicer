#!/bin/sh
# Build an opt-in local image from two already-acquired upstream archives.
set -eu
umask 077
[ "$#" -eq 2 ] || {
    echo "usage: sh $0 /path/to/official.AppImage /path/to/pinned-source.tar.gz" >&2
    exit 2
}
root=$(CDPATH='' cd -- "$(dirname -- "$0")/../.." && pwd -P)
here="$root/engines/orca-native"
reference="$root/qualification/comparisons/native-orca"

command -v docker >/dev/null || { echo 'Native Linux Docker is required.' >&2; exit 2; }
# Use the same local socket as the installed executor, not a caller context.
unset DOCKER_CONTEXT
export DOCKER_HOST=unix:///var/run/docker.sock
arch=$(sh "$root/tools/ci/native-platform.sh")

tmp=$(CDPATH='' cd -- "${TMPDIR:-/tmp}" && pwd -P)
case "$tmp/" in
    "$root/"*) echo 'Use a temporary directory outside the checkout.' >&2; exit 2 ;;
esac
work=$(mktemp -d "$tmp/orca-executor.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
trap 'exit 1' HUP INT TERM
context="$work/context"
mkdir "$context"
cp "$here/Dockerfile" "$here/executor.py" "$reference/reference.py" "$reference/snapshot.sources" "$context/"
python3 -IB -c '
import sys
from pathlib import Path
context, arch, image, source = sys.argv[1:]
sys.path.insert(0, context)
from reference import archive_inputs
archive_inputs(arch, Path(image), Path(source), stage=Path(context))
' "$context" "$arch" "$1" "$2" >&2

# docker build uses the selected daemon, not an independently selected buildx builder.
unset BUILDX_BUILDER
DOCKER_BUILDKIT=1 docker build --progress plain --platform "linux/$arch" \
    --iidfile "$work/image-id" "$context" >&2
id=$(cat "$work/image-id")
if ! printf '%s\n' "$id" | grep -Eq '^sha256:[0-9a-f]{64}$' ||
    [ "$(docker image inspect --format '{{.Id}} {{.Os}}/{{.Architecture}}' "$id")" != "$id linux/$arch" ]; then
    echo 'Build did not produce a matching local native Orca image ID.' >&2
    exit 1
fi
printf '%s\n' "$id"
