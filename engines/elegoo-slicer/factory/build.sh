#!/bin/sh
# Only in the offline, bounded ARM64 container. Keep stdout for the comparison.
set -eu
geometry=OFF
paths=OFF
binary=9eef4fbff5ab7ee956da52f2965dfcc24b71fd36624c354f975e6f6729724ea2
libraries=01d8c725be463b37a66b4c0beb4184e4978e5c756a3ba365e003eb2be92a06b8
if test "$1" = --walls || test "$1" = --paths; then
    geometry=ON
    binary=56ebb08ae4be554977e3ffb418a6eccec851c8106066eec4c56230e6bdb03b71
    libraries=bf02a60fe9c30214f14ba486d27e6f375d1878419a1dff529f2cb1bdd75f2cd2
    if test "$1" = --paths; then
        paths=ON
        binary=0a662d167a5c8d20a822599e01d26dd3bc08b4d461643ba3385587b83ed90d5d
        libraries=95f20537cae1a17d7be826b3dc93e31e10e605ea843c739ee5cf70b1970e6bc1
    fi
    python3 -I -c '
import json, sys
from pathlib import Path
sys.path.insert(0, "/probe")
from fixtures import box, digest, rib
for target in ("ECC", "ECC2"):
    Path(target + ".stl").write_bytes(rib(target))
for name, x, target, colour in [
    ("black", 124, "ECC", "black"),
    ("left", 116, "ECC2", "black"),
    ("white", 132, "ECC2", "white"),
]:
    data = box(x)
    inputs = json.loads(Path(f"/probe/{target}.json").read_bytes())["inputs"]
    if digest(data) != inputs[colour + ".stl"]:
        raise ValueError("changed mesh")
    Path(name + ".stl").write_bytes(data)
'
fi
cmake -GNinja -S /probe -B build -DGEOMETRY="$geometry" -DPATHS="$paths" >&2
cmake --build build -j1 >&2
echo "$binary  build/factory" | sha256sum -c - >&2
/lib/ld-linux-aarch64.so.1 --list build/factory > loader
awk '/ => / {print $3} /ld-linux/ {print $1}' loader | sort | xargs sha256sum > libraries
echo "$libraries  libraries" | sha256sum -c - >&2

timeout -k 2 30 build/factory > actual 2>&1 || { cat actual >&2; exit 1; }
cat actual >&2
diff -u - actual <<'EOF'
556 loaded, 0 substitutions
ECC ECC04 PECC04020 EPLAECC EPLAB00
ECC2 ECC204 PECC204020 EPLAECC2 EPLAB00
EOF
python3 -I -c '
import json
from pathlib import Path
bundle = {p.stem: p.read_text() for p in Path.cwd().glob("ECC*.json")}
bundle.update({p.name: p.read_text() for p in Path.cwd().glob("ECC*.walls")})
bundle.update({p.name: p.read_text() for p in Path.cwd().glob("ECC*.paths")})
bundle.update({p.name: p.read_text() for p in Path.cwd().glob("ECC*.rib")})
print(json.dumps(bundle))
'
