#!/bin/sh
# Inside the offline ARM64 container only. Keep stdout for comparison data.
set -eu
target=${1:-factory}
case "$target" in
    factory)
        elf=9da38bf75acbdb7893fd4fa3093806d797a9990752e41def937f6a3f114e0595
        closure=bf02a60fe9c30214f14ba486d27e6f375d1878419a1dff529f2cb1bdd75f2cd2 ;;
    pipeline)
        elf=21499f8bd646f8ec6f42392ae655091bc07a233fed826e5298b7acdbbc38390a
        closure=b5d8c04bc0053e2562732e2661e4a721438c3574f7330f74ec175789d05eb7ff
        cp /in/moved.stl . ;;
    *) exit 2 ;;
esac
cp -r /probe /tmp/probe
cmake -GNinja -S probe -B build >&2
cmake --build build -j1 >&2
echo "$elf  build/$target" | sha256sum -c - >&2
/lib/ld-linux-aarch64.so.1 --list "build/$target" > loader
awk '/ => / {print $3} /ld-linux/ {print $1}' loader > paths
sort paths > sorted
xargs sha256sum < sorted > libraries
echo "$closure  libraries" | sha256sum -c - >&2

ulimit -f 16384
timeout -k 2 30 "build/$target" > actual 2>&1 || { cat actual >&2; exit 1; }
sed -E 's/^\[[0-9:. -]+\] \[0x[0-9a-f]+\] //' actual > normalized
cat normalized >&2
cat > expected <<'EOF'
[trace]   Initializing StaticPrintConfigs
412 loaded, 0 substitutions
SM_U1 GP004 GFSL991 GFSL991
exclusion vertices: 0, control: 3
EOF
if test "$target" = pipeline; then
    cat >> expected <<'EOF'
collision control: original.stl is too close to exclusion area, there may be collisions when printing.
original processor warnings: [{"code":"1000C001","level":1,"message":"bed_temperature_too_high_than_filament","params":["0"]}]
moved processor warnings: [{"code":"1000C001","level":1,"message":"bed_temperature_too_high_than_filament","params":["0"]}]
EOF
fi
diff -u expected normalized >&2
python3 -I -c '
import json
import sys
from pathlib import Path
bundle = {k: Path(k + ".json").read_text() for k in ("source", "machine", "process", "filament")}
if sys.argv[1] == "pipeline":
    for name in ("original", "moved"):
        for suffix in (".json", ".applied.json", ".gcode"):
            key = name + suffix
            bundle[key] = Path(key).read_bytes().decode()
print(json.dumps(bundle))
' "$target"
