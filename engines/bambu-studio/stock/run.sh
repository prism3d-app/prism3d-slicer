#!/bin/sh
# Replay a stock WASM dependency check, never a vendor or historical build.
set -eu
compare=false
driver=browser.mjs
deadline=90
verify_mode=chromium
case "$#:${1:-}" in
    0:) target=artifacts; set -- symbol.txt object.sha256 archive.txt thread.txt ;;
    1:--cad) target=cad-artifacts; set -- cad.txt step.txt backup.txt ;;
    1:--contours) target=contour-artifacts; set -- contour.txt ;;
    1:--slice) target=slice-artifacts; set -- slice.txt ;;
    1:--chromium) target=slice-browser-artifacts; set -- ;;
    1:--sdk|1:--compare-sdk)
        if [ "$1" = --compare-sdk ]; then compare=true; fi
        target=slice-browser-artifacts; driver=sdk-browser.mjs; deadline=180; verify_mode=sdk; set -- ;;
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

if [ "$target" != slice-browser-artifacts ]; then
    tar -xOf "$work/evidence.tar" "$@"
    exit
fi

mkdir -p "$work/assets" "$work/browser/node_modules"
tar --no-same-owner -xf "$work/evidence.tar" -C "$work/assets"
if [ "$driver" = sdk-browser.mjs ]; then
    sh "$here/build-sdk-fixture.sh" "$work/assets" >&2
fi
cp -RL node_modules/playwright node_modules/playwright-core "$work/browser/node_modules/"
cp "$here/$driver" "$work/browser/"
chmod -R a+rX "$work/assets" "$work/browser"
image=mcr.microsoft.com/playwright@sha256:6e51ecafc37cbc4a35e851b5610767561f89e7f0de7d2e91032b74a24f854199
docker pull --platform "linux/$arch" "$image" >&2
docker run --platform "linux/$arch" --rm --pull never --network none --read-only \
    --user pwuser --tmpfs /tmp:rw,size=128m --memory=2g --memory-swap=2g --cpus=2 \
    --pids-limit=128 --cap-drop ALL --security-opt no-new-privileges -e HOME=/tmp \
    -v "$work/browser:/project:ro" -v "$work/assets:/assets:ro" -w /project "$image" \
    timeout "$deadline" node "$driver" /assets > "$work/capture.json"
python3 -B "$here/verify_archives.py" "$verify_mode" "$work/capture.json" "$work/assets/h3c"
if "$compare"; then
    sh "$here/../run.sh" --compare-sdk "$work/capture.json"
fi
