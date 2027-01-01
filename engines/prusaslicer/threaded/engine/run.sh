#!/bin/sh
# Compile and test the fixed, disposable Prusa headless browser fixture.
set -eu
[ "$#" -eq 0 ] || exit 2
unset DOCKER_CONTEXT BUILDX_BUILDER
export DOCKER_HOST=unix:///var/run/docker.sock
arch=$(sh tools/ci/native-platform.sh)
here=engines/prusaslicer/threaded
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
docker buildx build --platform "linux/$arch" --target engine-artifacts --output "type=tar,dest=$work/artifacts.tar" \
    -f "$here/Dockerfile" "$here" >&2
mkdir "$work/assets"
tar --no-same-owner -xf "$work/artifacts.tar" -C "$work/assets"
node --input-type=module -e '
    import { binaryStl, boxFixture } from "./qualification/resources/fixtures.mjs";
    process.stdout.write(binaryStl(boxFixture()));
' > "$work/assets/box.stl"
chmod a+r "$work/assets/box.stl"
image=mcr.microsoft.com/playwright@sha256:6e51ecafc37cbc4a35e851b5610767561f89e7f0de7d2e91032b74a24f854199
docker pull --platform "linux/$arch" "$image" >&2
docker run --platform "linux/$arch" --rm --pull never --network none --read-only \
    --user pwuser --tmpfs /tmp:rw,size=128m --memory=2g --memory-swap=2g --cpus=2 \
    --pids-limit=128 --cap-drop ALL --security-opt no-new-privileges -e HOME=/tmp \
    -v "$PWD/node_modules:/project/node_modules:ro" \
    -v "$PWD/$here/engine/browser.mjs:/project/browser.mjs:ro" \
    -v "$work/assets:/assets:ro" -w /project "$image" \
    timeout 100 node browser.mjs /assets
