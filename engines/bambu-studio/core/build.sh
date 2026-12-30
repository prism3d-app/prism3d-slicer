#!/bin/sh
# Only in the offline ARM64 container. Reserve stdout for the pinned evidence.
set -eu
cmake -GNinja -S /core -B build >&2
cmake --build build -j1 >&2
echo 'e2b8fa46c90b7c620ada5034da15a35ca94201ad0ba52baa6fac970c4fee1173  build/factory' | sha256sum -c - >&2
/lib/ld-linux-aarch64.so.1 --list build/factory > loader
awk '/ => / {print $3} /ld-linux/ {print $1}' loader | sort | xargs sha256sum > libraries
echo '6f015913777c99f2644875ee55ca3d5c060971d4b581ef4fce07297e19a3d8ef  libraries' | sha256sum -c - >&2
timeout -k 2 45 build/factory > actual 2>&1 || { cat actual >&2; exit 1; }
cat actual >&2
diff -u - actual >&2 <<'EOF'
2576 loaded, 0 substitutions
P1S_machine GM014
P1S_process GP004
P1S_basic GFSA00_34 GFA00
H3C_machine GM060
H3C_process GP259
H3C_basic GFSA00_44 GFA00
H3C_matte GFSA01_39 GFA01
EOF
python3 -I -c '
import json
from pathlib import Path
print(json.dumps({f.stem: json.loads(f.read_bytes()) for f in Path.cwd().glob("*.json")}, sort_keys=True))
' > settings
echo '9a8fc25c8a37c02519ef50e742b2619f43cda20ad6a6da96f2f2b727cdee8003  settings' | sha256sum -c - >&2

# Both upstream entry points compile without STEP. Neither is part of the
# executable path: section GC removes the scheduler and archive writer.
objects=build/CMakeFiles/factory.dir/libslic3r
nm -C --defined-only "$objects/Print.cpp.o" "$objects/Format/bbs_3mf.cpp.o" > units
grep -Fq ' T Slic3r::Print::process(' units
grep -Fq ' T Slic3r::store_bbs_3mf(' units
nm -C --defined-only build/factory > linked
grep -Fq ' T Slic3r::PerimeterGenerator::process_classic()' linked
if grep -Eq 'Slic3r::(Print::process|store_bbs_3mf|Model::read_from_step)\(' linked; then
    echo 'Review the headless link boundary' >&2
    exit 1
fi
cat settings
