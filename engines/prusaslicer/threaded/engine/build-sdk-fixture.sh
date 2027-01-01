#!/bin/sh
# Build the caller against only the installed public tarball. Worker glue
# is trusted harness code and can reuse the repository's Slic3r unpacker.
set -eu
out=$1
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
here=engines/prusaslicer/threaded/engine
package="$temp/node_modules/@prism3d/slicer"
mkdir -p "$package"
bun pm pack --ignore-scripts --filename "$temp/sdk.tgz" --quiet
tar -xzf "$temp/sdk.tgz" --strip-components=1 -C "$package"
cp "$here/sdk-consumer.ts" "$here/sdk-selection.ts" "$here/cli.mjs" "$temp/"
(cd "$temp" && bun build sdk-consumer.ts --target browser --outdir "$out")
bun build "$here/sdk.worker.ts" --target browser --outdir "$out"
