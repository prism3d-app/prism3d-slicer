#!/bin/sh
# Run from the repository root with a native Linux ARM64 Docker engine.
set -eu

case "$(docker info --format '{{.Architecture}}')" in
    aarch64|arm64) ;;
    *) echo 'This proof requires a native ARM64 Docker engine.' >&2; exit 1 ;;
esac

temp=$(mktemp -d)
image="prism3d-orca-proof-$(basename "$temp" | tr '[:upper:]' '[:lower:]')"
cleanup() {
    if [ -f "$temp/image.id" ]; then
        docker image rm "$image"
    fi
    rm -rf "$temp"
}
trap cleanup EXIT

docker buildx build --platform linux/arm64 --target proof --load \
    --iidfile "$temp/image.id" --tag "$image" engines/orca
docker run --rm --network none --read-only --cpus=1 --memory=1g \
    --pids-limit=64 --cap-drop ALL --security-opt=no-new-privileges "$image"
docker buildx build --platform linux/arm64 --target browser \
    --output "type=local,dest=$temp/browser" engines/orca
cp engines/orca/browser.sha256 "$temp/browser/"
(cd "$temp/browser" && shasum -a 256 -c browser.sha256)
