#!/bin/sh
# From the repository root. Only the build and driver acquisition need network.
set -eu

case "$#:${1-}" in
    0:) targets="browser browser-fine" ;;
    1:--probe) targets=diagnostic ;;
    *) echo "Usage: $0 [--probe]" >&2; exit 2 ;;
esac

image=mcr.microsoft.com/playwright@sha256:6e51ecafc37cbc4a35e851b5610767561f89e7f0de7d2e91032b74a24f854199
case "$(docker info --format '{{.Architecture}}')" in
    aarch64|arm64) ;;
    *) echo 'This replay requires native ARM64 Docker.' >&2; exit 1 ;;
esac

temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
mkdir -p "$temp/proof/driver" "$temp/proof/probe"
cp qualification/resources/*.mjs "$temp/proof/"
cp qualification/resources/probe/*.mjs "$temp/proof/probe/"
curl -fsSL https://registry.npmjs.org/playwright-core/-/playwright-core-1.66.1.tgz -o "$temp/driver.tgz"
sha=94fe5e7c097e8185a29c0c58e7bc3d366af1f38286e714f1c0d90ca7ec328041555c72cb8d222856a46a5b40e02652dc4ddaf8a8e2a3ca2c8c6f7b4b1f124102
(cd "$temp" && echo "$sha  driver.tgz" | shasum -a 512 -c - >&2)
tar -xzf "$temp/driver.tgz" --strip-components=1 -C "$temp/proof/driver"

for target in $targets; do
    if [ "$target" = diagnostic ]; then
        cat engines/orca/Dockerfile qualification/resources/probe/Dockerfile > "$temp/Dockerfile"
        docker buildx build --quiet --platform linux/arm64 --target "$target" \
            --build-context probe=qualification/resources/probe --build-context family=families/slic3r \
            -f "$temp/Dockerfile" --output "type=local,dest=$temp/proof/$target" engines/orca >&2
        cp qualification/resources/probe/diagnostic.sha256 "$temp/proof/$target/"
    else
        docker buildx build --quiet --platform linux/arm64 --target "$target" \
            --output "type=local,dest=$temp/proof/$target" engines/orca >&2
        cp "engines/orca/$target.sha256" "$temp/proof/$target/"
    fi
    (cd "$temp/proof/$target" && shasum -a 256 -c "$target.sha256" >&2)
done

# Independent cgroup peaks. Still collect the second result if the first
# build does not reproduce the historical deadline.
status=0
for target in $targets; do
    docker run --rm --init --network none --read-only --user pwuser \
        --cap-drop ALL --security-opt=no-new-privileges --tmpfs /tmp -e HOME=/tmp \
        -v "$temp/proof:/proof:ro" -w /proof "$image" \
        timeout -k 5s 6m node replay.mjs "$target" || status=1
done
exit "$status"
