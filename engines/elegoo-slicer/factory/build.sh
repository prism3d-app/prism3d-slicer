#!/bin/sh
# Only in the offline, bounded ARM64 container. Keep stdout for the settings.
set -eu
cmake -GNinja -S /probe -B build >&2
cmake --build build -j1 >&2
echo 'fd7bc7aabe6e2ed364235809e0d27471ebf9bc14e88493853bfb9db31fa44b64  build/factory' | sha256sum -c - >&2
/lib/ld-linux-aarch64.so.1 --list build/factory > loader
awk '/ => / {print $3} /ld-linux/ {print $1}' loader | sort | xargs sha256sum > libraries
echo '01d8c725be463b37a66b4c0beb4184e4978e5c756a3ba365e003eb2be92a06b8  libraries' | sha256sum -c - >&2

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
print(json.dumps({p.stem: p.read_text() for p in Path.cwd().glob("ECC*.json")}))
'
