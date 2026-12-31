#!/bin/sh
# Reproduce only the locked stock and fine workers, not patched diagnostics.
set -eu
[ "$#" -eq 0 ] || { echo 'Only the frozen U1 resource replay is available.' >&2; exit 2; }
image=mcr.microsoft.com/playwright@sha256:6e51ecafc37cbc4a35e851b5610767561f89e7f0de7d2e91032b74a24f854199
case "$(docker info --format '{{.Architecture}}')" in
    aarch64|arm64) ;;
    *) echo 'Unsupported environment: this replay requires native ARM64 Docker.' >&2; exit 1 ;;
esac

temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
mkdir -p "$temp/proof/driver"
cp qualification/resources/*.mjs "$temp/proof/"
for directory in probe phases reuse full export; do
    mkdir "$temp/proof/$directory"
    cp qualification/resources/"$directory"/*.mjs "$temp/proof/$directory/"
done
curl -fsSL https://registry.npmjs.org/playwright-core/-/playwright-core-1.66.1.tgz -o "$temp/driver.tgz"
sha=94fe5e7c097e8185a29c0c58e7bc3d366af1f38286e714f1c0d90ca7ec328041555c72cb8d222856a46a5b40e02652dc4ddaf8a8e2a3ca2c8c6f7b4b1f124102
(cd "$temp" && echo "$sha  driver.tgz" | shasum -a 512 -c - >&2)
tar -xzf "$temp/driver.tgz" --strip-components=1 -C "$temp/proof/driver"

for target in browser browser-fine; do
    docker buildx build --quiet --platform linux/arm64 --target "$target" \
        --output "type=local,dest=$temp/proof/$target" engines/orca >&2
    (cd "$temp/proof/$target" && shasum -a 256 -c - >&2) < "engines/orca/$target.sha256"
done

status=0
for target in browser browser-fine; do
    docker run --rm --init --network none --read-only --user pwuser \
        --cpus=2 --memory=4g --memory-swap=4g --pids-limit=512 \
        --cap-drop ALL --security-opt=no-new-privileges --tmpfs /tmp -e HOME=/tmp \
        -v "$temp/proof:/proof:ro" -w /proof "$image" \
        timeout -k 5s 6m node replay.mjs "$target" chromium "" default || status=1
done
exit "$status"
