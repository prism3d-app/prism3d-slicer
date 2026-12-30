#!/bin/sh
# Only in the offline ARM64 container. Reserve stdout for the pinned evidence.
set -eu
cmake -GNinja -S /core -B build >&2
cmake --build build -j1 >&2
echo 'c0411affd6f9196c5f9ed977a465857ccdef2ccbe6eab38c0bc846eb420a4dfd  build/factory' | sha256sum -c - >&2
/lib/ld-linux-aarch64.so.1 --list build/factory > loader
awk '/ => / {print $3} /ld-linux/ {print $1}' loader | sort | xargs sha256sum > libraries
echo '52542cdc54c3fd64b2a874289be8056e0561479fa5c2714046c7fb6a79a43ab1  libraries' | sha256sum -c - >&2
nm -C --defined-only build/factory > linked
for entry in 'PerimeterGenerator::process_classic' 'Print::apply' 'Print::validate' \
    'Print::process' 'Print::export_gcode' 'store_bbs_3mf'; do
    grep -Fq " T Slic3r::$entry(" linked
done
if grep -Eq 'Slic3r::(Model::read_from_step|_BBS_Backup_Manager::|run_post_process_scripts)' linked; then
    echo 'Review the headless link boundary' >&2
    exit 1
fi

# Run on one permitted CPU like the controls. The file cap and tmpfs are
# outer limits, not a replacement for a bounded production ZIP writer.
ulimit -f 16384
timeout -k 2 45 python3 -I -c '
import os
os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
os.execl("build/factory", "build/factory")
' > log 2>&1 || { cat log >&2; exit 1; }
sed -E 's/^\[[0-9:. -]+\] \[0x[0-9a-f]+\] //' log > actual
cat actual >&2
diff -u - actual >&2 <<'EOF'
2576 loaded, 0 substitutions
P1S_machine GM014
P1S_process GP004
P1S_basic GFSA00_34 GFA00
exclusion: box is too close to exclusion area, there may be collisions when printing.

[warning] [SupportParameters.hpp:214 SupportParameters] tree support default to organic support
P1S moves: 441 warnings: []
H3C_machine GM060
H3C_process GP259
H3C_basic GFSA00_44 GFA00
exclusion: box is too close to exclusion area, there may be collisions when printing.

[warning] [SupportParameters.hpp:214 SupportParameters] tree support default to organic support
[error]   [GCodeProcessor.cpp:6045 process_T] Invalid T command (T65535).
H3C moves: 395 warnings: []
H3C_matte GFSA01_39 GFA01
exclusion: box is too close to exclusion area, there may be collisions when printing.

[warning] [SupportParameters.hpp:214 SupportParameters] tree support default to organic support
[warning] [SupportParameters.hpp:214 SupportParameters] tree support default to organic support
[error]   [GCodeProcessor.cpp:6045 process_T] Invalid T command (T65535).
pair moves: 1676 warnings: []
EOF
python3 -I -c '
import json
from pathlib import Path
print(json.dumps({f.stem: json.loads(f.read_bytes()) for f in Path.cwd().glob("*.json")}, sort_keys=True))
' > settings
echo '9a8fc25c8a37c02519ef50e742b2619f43cda20ad6a6da96f2f2b727cdee8003  settings' | sha256sum -c - >&2

python3 -I /core/transition.py >&2
python3 -B /core/verify.py >&2
cat settings
