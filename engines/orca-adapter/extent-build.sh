#!/bin/sh
# Build only. Derive the worker from a freshly verified compact control.
set -eu
case "$#:${1-}" in 0:|1:amd64|1:arm64) ;; *) exit 2 ;; esac
dir=engines/orca-adapter
control=target/orca-compact
out=target/orca-extent
pins=$(python3 -B -m engines.orca-adapter.artifacts compact)
echo 'Rebuilding compact control:' >&2
sh "$dir/build.sh" --compact "$@" >&2
printf '%s\n' "$pins" | (cd "$control" && shasum -a 256 -c - >&2)

mkdir -p "$out"
cp "$control/catalog.json" "$control/plate.mjs" "$control/plate.wasm" \
    "$control/consumer.ts" "$control/selection.ts" "$control/port.ts" \
    "$control/tsconfig.json" "$dir/extent.ts" "$out/"
sed 's|from "\./port";|from "./extent";|' "$control/test.worker.ts" > "$out/test.worker.ts"
grep -Fq 'import { bind, type Native } from "./extent";' "$out/test.worker.ts"
bunx tsc --noEmit -p "$out" >&2
bun build "$out/consumer.ts" "$out/test.worker.ts" --target browser --outdir "$out" >&2
echo 'Proposed extent SDK digests (build only):' >&2
(cd "$out" && shasum -a 256 catalog.json plate.mjs plate.wasm test.worker.js)
