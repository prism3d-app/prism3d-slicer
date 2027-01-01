#!/bin/sh
# Pack a browser adapter without repinning upstream inputs.
set -eu

case "$#:${1-}" in
    1:*.tgz) ;;
    *) echo 'Usage: sh engines/orca-adapter/pack-browser.sh OUTPUT.tgz' >&2; exit 2 ;;
esac
case "$1" in
    /*) output=$1 ;;
    *) output=$PWD/$1 ;;
esac
if [ -d "$output" ]; then
    echo 'The output must be an archive file, not a directory.' >&2
    exit 2
fi

# Write the finished archive beside the destination so failures cannot leave
# a partial tarball or replace an existing one before the checks succeed.
temp=$(mktemp -d "$(dirname "$output")/.slicer-orca.XXXXXX")
trap 'rm -rf "$temp"' EXIT
src=engines/orca-adapter
out=target/orca-adapter
python3 -B -m engines.orca-adapter.artifacts > "$temp/lock"
mkdir "$temp/artifacts"
cp "$out/catalog.json" "$out/plate.mjs" "$out/plate.wasm" "$out/test.worker.js" "$temp/artifacts/"
(cd "$temp/artifacts" && shasum -a 256 -c - >&2) < "$temp/lock"

package=$temp/package
mkdir -p "$package/assets"
mv "$temp/artifacts/catalog.json" "$temp/artifacts/plate.wasm" "$package/assets/"
cp "$src/browser-package.json" "$package/package.json"
cp "$src/browser-package.d.ts" "$package/index.d.ts"
cp "$src/browser-package.md" "$package/README.md"
cp LICENSE "$package/LICENSE"

python3 -B - "$temp" "$src" <<'PY'
import hashlib
import json
import subprocess
import sys
from pathlib import Path

stage, src = (Path(arg).resolve() for arg in sys.argv[1:])


def absolute_import(path):
    return json.dumps(str(path))


def bundle(name, source, output):
    entry = stage / f"{name}.ts"
    entry.write_text(source)
    # Do not embed the temporary directory or checkout path in the bundle.
    subprocess.run([
        "bun", "build", str(entry), "--target", "browser", "--format", "esm",
        "--minify-whitespace", "--outfile", str(output),
    ], check=True)


# The comparison worker does not support a verified Blob URL. Bundle the
# trusted browser worker against the very copy of the glue we checked above.
worker = stage / "package/assets/browser.worker.js"
bundle("worker", f"""\
import create from {absolute_import(stage / "artifacts/plate.mjs")};
import {{ installOrcaWorker }} from {absolute_import(src / "browser-worker.ts")};
installOrcaWorker(create);
""", worker)
with worker.open("rb") as file:
    worker_digest = hashlib.file_digest(file, "sha256").hexdigest()

lock = (stage / "lock").read_text()
reviewed = {name: digest for digest, name in (line.split() for line in lock.splitlines())}
pins = {"wasm": reviewed["plate.wasm"], "catalog": reviewed["catalog.json"], "worker": worker_digest}
bundle("adapter", f"""\
import {{ createOrcaAdapter }} from {absolute_import(src / "browser-adapter.ts")};
export const openOrca = createOrcaAdapter({json.dumps(pins)});
""", stage / "package/index.js")
PY
tar -czf "$temp/archive.tgz" -C "$temp" package
mv "$temp/archive.tgz" "$output"
