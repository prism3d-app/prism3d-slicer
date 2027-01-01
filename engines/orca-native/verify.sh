#!/bin/sh
# Local install check using exact upstream inputs, no publishing or app checkout.
set -eu
test "$#" -eq 2
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
src=engines/orca-native
image=$(sh "$src/build.sh" "$@")
bun pm pack --ignore-scripts --filename "$temp/sdk.tgz" --quiet
sh "$src/pack.sh" "$temp/orca.tgz"
cp "$src/example/check.ts" "$temp/"
bun -e 'import { boxFixture } from "./qualification/resources/fixtures.mjs"; await Bun.write(process.argv[1], boxFixture());' "$temp/box.f32"
cd "$temp"
printf '%s\n' '{"private":true,"type":"module","dependencies":{"@prism3d/slicer":"file:./sdk.tgz","@prism3d/slicer-orca-native":"file:./orca.tgz"}}' > package.json
bun install --offline --ignore-scripts --cache-dir "$temp/cache"
bun run check.ts "$image"
