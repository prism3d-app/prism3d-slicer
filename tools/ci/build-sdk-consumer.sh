#!/bin/sh
# Compile the test from a consumer directory with only the packed public SDK.
set -eu
out="$PWD/target/sdk-browser"
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
package="$temp/node_modules/@prism3d/slicer"
mkdir -p "$package"
bun pm pack --ignore-scripts --filename "$temp/sdk.tgz" --quiet
tar -xzf "$temp/sdk.tgz" --strip-components=1 -C "$package"
cp packages/sdk/browser/*.ts "$temp/"
(cd "$temp" && bun build consumer.ts triangle.worker.ts --target browser --outdir "$out")
