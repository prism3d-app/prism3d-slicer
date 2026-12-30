#!/bin/sh
# Inside the offline ARM64 container only. Keep stdout for comparison data.
set -eu
target=${1:-factory}
if test "$target" = draw; then target=scan; fi
project=/bin/project
project_sha=fb00d1b5700ef73807d07ccee5bbe9dfb6606ad6e973370c1b7af13da73321bc
case "$target" in
    walls)
        target=project
        project=/bin/observer
        project_sha=$(awk '$2 == "observer" {print $1}' /walls.sha256) ;;
    fill|scan)
        project=/bin/$target-observer
        project_sha=$(awk -v name="$target-observer" '$2 == name {print $1}' "/$target.sha256")
        target=project
        ;;
esac
case "$target" in
    factory)
        elf=9da38bf75acbdb7893fd4fa3093806d797a9990752e41def937f6a3f114e0595
        closure=bf02a60fe9c30214f14ba486d27e6f375d1878419a1dff529f2cb1bdd75f2cd2 ;;
    pipeline|project)
        elf=8e0fa3d6fc56cff49f1f608edba76526b55f161e7a10f227a6f173ee02f29a74
        closure=b5d8c04bc0053e2562732e2661e4a721438c3574f7330f74ec175789d05eb7ff ;;
    *) exit 2 ;;
esac
if test "$target" = project; then
    binary=/bin/pipeline
else
    cp -r /probe /tmp/probe
    cmake -GNinja -S probe -B build >&2
    cmake --build build -j1 >&2
    binary="build/$target"
fi

probe() {
    echo "$2  $1" | sha256sum -c - >&2
    /lib/ld-linux-aarch64.so.1 --list "$1" > loader
    awk '/ => / {print $3} /ld-linux/ {print $1}' loader > paths
    sort paths > sorted
    xargs sha256sum < sorted > libraries
    echo "$closure  libraries" | sha256sum -c - >&2
    timeout -k 2 30 "$1" > actual 2>&1 || { cat actual >&2; exit 1; }
    sed -E 's/^\[[0-9:. -]+\] \[0x[0-9a-f]+\] //' actual > normalized
    cat normalized >&2
    python3 -IB /probe/diagnostics.py expected normalized
}

ulimit -f 16384
cat > expected <<'EOF'
[trace]   Initializing StaticPrintConfigs
412 loaded, 0 substitutions
SM_U1 GP004 GFSL991 GFSL991
exclusion vertices: 0, control: 3
EOF
if test "$target" != factory; then
    cat >> expected <<'EOF'
collision control: original.stl is too close to exclusion area, there may be collisions when printing.
original processor warnings: [{"code":"1000C001","level":1,"message":"bed_temperature_too_high_than_filament","params":["0"]}]
moved processor warnings: [{"code":"1000C001","level":1,"message":"bed_temperature_too_high_than_filament","params":["0"]}]
EOF
fi
probe "$binary" "$elf"
if test "$target" = project; then
    # Both probes export to the same absolute /tmp paths. Keep the original
    # bytes separate before running the second ELF in its own working dir.
    mkdir project control
    mv original.gcode moved.gcode control/
    python3 -IB -c '
import json
from pathlib import Path
from qualification.snapmaker import factory
bundle = {k: Path(k + ".json").read_text() for k in ("source", "machine", "process", "filament")}
_, presets = factory.prepare(bundle, json.loads(Path("/pins.json").read_bytes()))
for kind, data in presets.items():
    Path("project", kind + ".json").write_bytes(data)
'
    (
        cd project
        sed '2,4c\[warning] no filament colors found in projects' ../expected > expected
        probe "$project" "$project_sha"
        mv /tmp/original.gcode /tmp/moved.gcode .
    )
    if test "$1" = draw; then
        # Observe a second Print. The uninstrumented probe remains the
        # reference for all settings, geometry, release and path gates.
        mkdir draw
        cp project/machine.json project/process.json project/filament.json project/expected draw/
        (
            cd draw
            probe /bin/draw-observer "$(awk '$2 == "draw-observer" {print $1}' /draw.sha256)"
            mv /tmp/original.gcode /tmp/moved.gcode .
        )
    fi
    mv control/*.gcode .
fi
python3 -I -c '
import json
import sys
from pathlib import Path
bundle = {k: Path(k + ".json").read_text() for k in ("source", "machine", "process", "filament")}
if sys.argv[1] != "factory":
    for name in ("original", "moved"):
        for suffix in (".json", ".applied.json", ".gcode"):
            key = name + suffix
            bundle[key] = Path(key).read_bytes().decode()
if sys.argv[1] == "project":
    outputs = ["project.json"] + [
        name + suffix for name in ("original", "moved")
        for suffix in (".json", ".applied.json", ".gcode", ".contours.json")
    ]
    stages = {
        "/bin/project": (),
        "/bin/observer": ("walls",),
        "/bin/fill-observer": ("walls", "fill"),
        "/bin/scan-observer": ("walls", "fill", "scan"),
    }
    for stage in stages[sys.argv[2]]:
        outputs.extend([f"original.{stage}.json", f"moved.{stage}.json"])
    bundle["project"] = {k: Path("project", k).read_bytes().decode() for k in outputs}
    if sys.argv[3] == "draw":
        from qualification.snapmaker import capture
        for key in outputs:
            control = Path("project", key).read_bytes()
            traced = Path("draw", key).read_bytes()
            if key.endswith(".gcode"):
                control, traced = capture.output(control), capture.output(traced)
            if control != traced:
                sys.exit(f"native draw trace changed {key}")
        # Print processes original then moved, one surface per exterior layer.
        for layer in (0, 14):
            rows = Path("draw", f"draw-{layer}").read_text().splitlines()
            for name, row in zip(("original", "moved"), rows, strict=True):
                bundle["project"][f"{name}.draw-{layer}"] = list(map(float, row.split()))
print(json.dumps(bundle))
' "$target" "$project" "${1:-factory}"
