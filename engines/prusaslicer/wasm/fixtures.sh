#!/bin/sh
# Inside the native image. Only the fixture tar stream goes to stdout.
set -eu
sha256sum -c candidate.sha256 reference.sha256 >&2
sha256sum --quiet -c build.sha256 >&2
timeout 360 /prusa-check >&2
cd /tmp
timeout 20 /reference >&2
sha256sum -- * >&2
observe() {
    # The observer also writes geometry and codec files. Never overwrite
    # the controls or send duplicate inputs to the browser.
    mkdir observer
    cp ./*.gcode ./*.bgcode observer/
    (cd observer && timeout 20 "/$1-reference" >&2)
    for mesh in box roof hollow islands; do
        cmp "$mesh.xyz" "observer/$mesh.xyz"
        mv "observer/$mesh.plan" "$mesh.$1"
    done
    rm -r observer
}
case "${1-}" in
    "") ;;
    --surface) observe surface ;;
    --pattern) observe surface; observe pattern ;;
    *) exit 2 ;;
esac
tar cf - ./*
