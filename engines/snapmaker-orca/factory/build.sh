#!/bin/sh
# Inside the offline ARM64 container only. Keep stdout for the four exports.
set -eu
cp -r /probe /tmp/probe
cmake -GNinja -S probe -B build >&2
cmake --build build -j1 >&2
echo '9da38bf75acbdb7893fd4fa3093806d797a9990752e41def937f6a3f114e0595  build/factory' | sha256sum -c - >&2
/lib/ld-linux-aarch64.so.1 --list build/factory > loader
awk '/ => / {print $3} /ld-linux/ {print $1}' loader > paths
sort paths > sorted
xargs sha256sum < sorted > libraries
echo 'bf02a60fe9c30214f14ba486d27e6f375d1878419a1dff529f2cb1bdd75f2cd2  libraries' | sha256sum -c - >&2

timeout -k 2 30 build/factory > actual 2>&1 || { cat actual >&2; exit 1; }
sed -E 's/^\[[0-9:. -]+\] \[0x[0-9a-f]+\] //' actual > normalized
cat normalized >&2
diff -u - normalized >&2 <<'EOF'
[trace]   Initializing StaticPrintConfigs
412 loaded, 0 substitutions
SM_U1 GP004 GFSL991 GFSL991
exclusion vertices: 0, control: 3
EOF
python3 -I -c '
import json
from pathlib import Path
print(json.dumps({k: Path(k + ".json").read_text() for k in ("source", "machine", "process", "filament")}))
'
