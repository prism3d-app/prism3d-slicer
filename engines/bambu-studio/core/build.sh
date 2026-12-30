#!/bin/sh
# Only in the offline ARM64 container. Reserve stdout for the pinned settings.
set -eu
cmake -GNinja -S /core -B build >&2
cmake --build build -j1 >&2
echo '38c886d454ccc98473c4f544638b41b2e279dbc2c88d8a5b1853d26fe0d051ad  build/factory' | sha256sum -c - >&2
/lib/ld-linux-aarch64.so.1 --list build/factory > loader
awk '/ => / {print $3} /ld-linux/ {print $1}' loader | sort | xargs sha256sum > libraries
echo '0fa183cc0f0449d0b737b61d32215f2b5e00a77af8885d482b3464da840810eb  libraries' | sha256sum -c - >&2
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
echo '160d3e2ae89c756653c87d3174fea775e68db432419b6b1a68aba9b6873579da  settings' | sha256sum -c - >&2

# Reproduce the next boundary with the same definitions and headers.
for unit in Print.cpp Format/bbs_3mf.cpp; do
    if g++ -std=c++17 -DBOOST_ALL_DYN_LINK -DNDEBUG -DTBB_USE_CAPTURED_EXCEPTION=0 -DUSE_TBB \
        -I/tmp/build -I/vendor/src -I/vendor/src/libslic3r -I/vendor/src/clipper2/Clipper2Lib/include \
        -I/vendor/src/eigen -I/vendor/src/libigl -fsigned-char -ffp-contract=off \
        -fsyntax-only "/vendor/src/libslic3r/$unit" > diagnostic 2>&1; then
        echo "$unit now compiles; review the headless boundary" >&2
        exit 1
    fi
    cat diagnostic >&2
    grep -Fq 'fatal error: XCAFDoc_DocumentTool.hxx: No such file or directory' diagnostic
done
cat settings
