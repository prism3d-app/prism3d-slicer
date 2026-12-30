#!/bin/sh
# Inside the native image. Only the fixture tar stream goes to stdout.
set -eu
sha256sum -c candidate.sha256 reference.sha256 >&2
sha256sum --quiet -c build.sha256 >&2
timeout 360 /prusa-check >&2
cd /tmp
timeout 20 /reference >&2
sha256sum -- * >&2
if [ "${1-}" = --surface ]; then
    # The observer also writes geometry and codec files. Never overwrite
    # the controls or send duplicate inputs to the browser.
    mkdir observer
    cp ./*.gcode ./*.bgcode observer/
    (cd observer && timeout 20 /surface-reference >&2)
    for mesh in box roof hollow islands; do
        cmp "$mesh.xyz" "observer/$mesh.xyz"
        mv "observer/$mesh.plan" "$mesh.surface"
    done
    rm -r observer
fi
tar cf - ./*
