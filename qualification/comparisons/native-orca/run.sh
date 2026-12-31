#!/bin/sh
# Fixed local experiment. No asset downloads, caller models, or engine options.
set -eu
umask 077
case "$#:${1-}" in
    1:--stage) staging=yes ;;
    2:*) staging=no ;;
    *) echo "usage: sh $0 --stage | /path/to/official.AppImage /path/to/pinned-source.tar.gz" >&2
       exit 2 ;;
esac
root=$(CDPATH='' cd -- "$(dirname -- "$0")/../../.." && pwd -P)
here="$root/qualification/comparisons/native-orca"

if [ "$staging" = no ]; then
    command -v docker >/dev/null || { echo 'Native Linux Docker is required.' >&2; exit 2; }
    if [ -n "${DOCKER_HOST:-}" ] && [ -n "${DOCKER_CONTEXT:-}" ]; then
        echo 'Select the local Docker daemon with DOCKER_HOST or DOCKER_CONTEXT, not both.' >&2
        exit 2
    fi
    endpoint=${DOCKER_HOST:-$(docker context inspect --format '{{.Endpoints.docker.Host}}')}
    case "$endpoint" in
        unix:///*) ;;
        *) echo 'Use a local Docker Unix socket.' >&2; exit 2 ;;
    esac
    arch=$(sh "$root/tools/ci/native-platform.sh")
fi

tmp=$(CDPATH='' cd -- "${TMPDIR:-/tmp}" && pwd -P)
case "$tmp/" in
    "$root/"*) echo 'Use a temporary directory outside the checkout.' >&2; exit 2 ;;
esac
work=$(mktemp -d "$tmp/orca-native.XXXXXXXX")
context="$work/context"
tag="orca-native:$(basename "$work")"
keep=no
cleanup() {
    if [ -s "$work/image-id" ]; then docker image rm "$tag" >/dev/null || :; fi
    if [ "$keep" = no ]; then rm -rf -- "$work"; fi
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
mkdir "$context"
# The build context is exactly these files and the two verified archives.
cp "$here/Dockerfile" "$here/snapshot.sources" "$here/reference.py" "$context/"
(
    cd "$root"
    env -i "PATH=$PATH" LC_ALL=C node --input-type=module -e '
        import { binaryStl, boxFixture } from "./qualification/resources/fixtures.mjs";
        process.stdout.write(binaryStl(boxFixture()));
    '
) > "$context/box.stl"

if [ "$staging" = yes ]; then
    python3 -IB "$here/reference.py" stage "$context" > "$work/inputs.json"
else
    python3 -IB "$here/reference.py" stage "$context" "$@"
    # Use the selected local Docker engine's default builder, not a remote
    # buildx builder selected through the environment.
    unset BUILDX_BUILDER
    DOCKER_BUILDKIT=1 docker build --platform "linux/$arch" --iidfile "$work/image-id" \
        --tag "$tag" "$context" >&2
    docker run --rm --pull never --platform "linux/$arch" --network none --read-only \
        --user 65534:65534 --cap-drop ALL --security-opt no-new-privileges \
        --ipc none --cgroupns private --log-driver none \
        --cpus 2 --memory 2g --memory-swap 2g --pids-limit 128 \
        --ulimit core=0 --ulimit fsize=2097152 \
        --tmpfs /tmp:rw,nosuid,nodev,noexec,size=64m,mode=1777 \
        "$(cat "$work/image-id")" > "$work/capture.partial"
    mv -- "$work/capture.partial" "$work/capture.tar"
    rm -rf -- "$context"
fi
keep=yes
printf '%s\n' "$work"
