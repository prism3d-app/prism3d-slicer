#!/bin/sh
# Run from the trusted checkout, never from a supplied archive.
set -eu
if [ "$#" -ne 2 ]; then
    echo "Usage: $0 OFFER NEW_OUTPUT_DIRECTORY" >&2
    exit 2
fi
python3 -B -m tools.ci.orca_offer check "$1"
mkdir "$2"
offer=$(cd "$1" && pwd)
out=$(cd "$2" && pwd)
tools="$offer/tools/ci/orca_relink"
cat "$offer/engines/orca/Dockerfile.local" "$tools/Dockerfile.append" > "$out/Dockerfile"
docker buildx build --platform linux/arm64 --network=none --target kits \
    --build-context "relink=$tools" --output "type=local,dest=$out/kits" \
    -f "$out/Dockerfile" "$offer/engines/orca"
for variant in stock fine; do
    lock=browser
    if [ "$variant" = fine ]; then lock=browser-fine; fi
    docker buildx build --platform linux/arm64 --network=none --no-cache-filter relinked \
        --output "type=local,dest=$out/$variant" -f "$tools/Dockerfile" "$out/kits/$variant"
    (cd "$out/$variant" && shasum -a 256 -c -) < "$offer/engines/orca/$lock.sha256"
done
