#!/bin/sh
# Run from the repository root with a native Linux ARM64 Docker engine.
set -eu

case "$#:${1-}" in
    0:|1:--with-native) ;;
    *) echo "Usage: $0 [--with-native]" >&2; exit 2 ;;
esac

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
for target in browser browser-fine; do
    docker buildx build --platform linux/arm64 --target "$target" \
        --output "type=local,dest=$temp/$target" engines/orca
    cp "engines/orca/$target.sha256" "$temp/$target/"
    (cd "$temp/$target" && shasum -a 256 -c "$target.sha256")
done

# The second full core compile is opt-in. Rerun both slices even on a warm build.
if [ "${1-}" = --with-native ]; then
    docker buildx build --platform linux/arm64 --target comparison --no-cache-filter native \
        --output "type=local,dest=$temp/comparison" engines/orca
    python3 -B engines/orca/native/verify.py "$temp/comparison"
fi
