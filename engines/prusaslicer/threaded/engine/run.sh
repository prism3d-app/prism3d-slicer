#!/bin/sh
# Compile and test the fixed, disposable Prusa headless browser fixture.
set -eu
case "$#:${1:-}" in
    0:) driver=browser.mjs; deadline=100; set -- ;;
    1:--sdk) driver=sdk-browser.mjs; deadline=180; set -- ;;
    1:--comparison-input) driver=sdk-browser.mjs; deadline=180 ;;
    *) exit 2 ;;
esac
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
if [ "$driver" = sdk-browser.mjs ]; then
    sh "$here/engine/build-sdk-fixture.sh" "$work/assets" >&2
fi
# pwuser runs the browser, even when the checkout was installed with a
# private umask. Stage copies rather than chmod shared package-cache files.
mkdir "$work/node_modules"
cp -RL node_modules/playwright node_modules/playwright-core "$work/node_modules/"
cp "$here/engine/$driver" "$work/browser.mjs"
cp "$here/engine/cli.mjs" "$work/cli.mjs"
chmod -R a+rX "$work/assets" "$work/node_modules" "$work/browser.mjs" "$work/cli.mjs"
image=mcr.microsoft.com/playwright@sha256:6e51ecafc37cbc4a35e851b5610767561f89e7f0de7d2e91032b74a24f854199
docker pull --platform "linux/$arch" "$image" >&2
docker run --platform "linux/$arch" --rm --pull never --network none --read-only \
    --user pwuser --tmpfs /tmp:rw,size=128m --memory=2g --memory-swap=2g --cpus=2 \
    --pids-limit=128 --cap-drop ALL --security-opt no-new-privileges -e HOME=/tmp \
    -v "$work/node_modules:/project/node_modules:ro" \
    -v "$work/browser.mjs:/project/browser.mjs:ro" \
    -v "$work/cli.mjs:/project/cli.mjs:ro" \
    -v "$work/assets:/assets:ro" -w /project "$image" \
    timeout "$deadline" node browser.mjs /assets "$@"
