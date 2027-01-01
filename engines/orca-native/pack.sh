#!/bin/sh
# Local host adapter only. The native engine is installed as a separate image.
set -eu
case "$#:${1-}" in
    1:*.tgz) ;;
    *) echo 'Usage: sh engines/orca-native/pack.sh OUTPUT.tgz' >&2; exit 2 ;;
esac
output=$1
test ! -d "$output"
temp=$(mktemp -d "$(dirname "$output")/.orca-native-sdk.XXXXXX")
trap 'rm -rf "$temp"' EXIT
src=engines/orca-native
package=$temp/package
mkdir "$package"
cp "$src/native-package.json" "$package/package.json"
cp "$src/README.md" LICENSE "$package/"
cp "$src/api.d.ts" "$package/index.d.ts"
bun build "$src/adapter.ts" --target node --external '@prism3d/slicer*' --minify-whitespace --outfile "$package/index.js"
tar -czf "$temp/archive.tgz" -C "$temp" package
mv "$temp/archive.tgz" "$output"
