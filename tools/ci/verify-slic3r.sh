#!/bin/sh
# Synthetic ports only. Run from the repository root after the frozen Bun install.
set -eu
arch=$(sh "$(dirname "$0")/native-platform.sh" "$@")
out=target/slic3r
tests=families/slic3r/tests
mkdir -p "$out"
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
for port in default integer broken rebuilt; do
    docker buildx build --platform "linux/$arch" --network=none --build-arg "PORT=$port" \
        --output "type=local,dest=$temp/$port" -f "$tests/Dockerfile" families/slic3r
    cp "$temp/$port/fixture.wasm" "$out/$port.wasm"
    sha256sum "$out/$port.wasm"
done
bun build "$tests/consumer.ts" "$tests/fixture.worker.ts" --target browser --outdir "$out"
# Mount only the host harness and its local dependencies. No engine tree,
# browser cache, registry credentials or network in the execution container.
docker run --rm --platform "linux/$arch" --network none --read-only --tmpfs /tmp:rw,size=512m \
    --user pwuser --cap-drop ALL --security-opt=no-new-privileges -e HOME=/tmp \
    -v "$PWD/node_modules:/project/node_modules:ro" \
    -v "$PWD/$out:/project/target/slic3r:ro" \
    -v "$PWD/$tests/browser.mjs:/project/browser.mjs:ro" -w /project \
    mcr.microsoft.com/playwright@sha256:6e51ecafc37cbc4a35e851b5610767561f89e7f0de7d2e91032b74a24f854199 \
    timeout 75 node browser.mjs
