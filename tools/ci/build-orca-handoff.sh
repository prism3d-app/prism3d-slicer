#!/bin/sh
# Install only local tarballs into a new project, then build its browser caller.
set -eu
test "$#" -eq 2
archive=$(realpath "$1")
web=$(realpath "$2")
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
bun pm pack --ignore-scripts --filename "$temp/sdk.tgz" --quiet
cp "$archive" "$temp/orca.tgz"
cp engines/orca-adapter/example/browser.ts "$temp/"
cd "$temp"
printf '%s\n' '{"private":true,"type":"module","dependencies":{"@prism3d/slicer":"file:./sdk.tgz","@prism3d/slicer-orca":"file:./orca.tgz"}}' > package.json
bun install --offline --ignore-scripts --cache-dir "$temp/cache"
bun build browser.ts --target browser --outfile "$web/handoff.js"
cp -R node_modules/@prism3d/slicer-orca/assets "$web/orca-assets"
