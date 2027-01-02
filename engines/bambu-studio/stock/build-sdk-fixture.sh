#!/bin/sh
# Only the consumer is built against the installed SDK tarball. Trusted
# worker glue can reuse the repository's Slic3r worker unpacker.
set -eu
out=$1
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
here=engines/bambu-studio/stock
package="$temp/node_modules/@prism3d/slicer"
mkdir -p "$package"
bun pm pack --ignore-scripts --filename "$temp/sdk.tgz" --quiet
tar -xzf "$temp/sdk.tgz" --strip-components=1 -C "$package"
cp "$here/sdk-consumer.ts" "$here/sdk-fixture.ts" "$temp/"
(cd "$temp" && bun build sdk-consumer.ts --target browser --outdir "$out")
bun build "$here/sdk.worker.ts" --target browser --outdir "$out"
