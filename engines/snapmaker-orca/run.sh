#!/bin/sh
# Acquire public inputs, then repeat the fixed offline release experiment.
set -eu
cd "$(dirname "$0")/../.."
engine=engines/snapmaker-orca
case "$*" in
    "") module=capture ;;
    --factory|--pipeline|--project) module=${1#--} ;;
    --wasm|--walls-build|--fill-build|--scan-build|--draw-build|--singleton-build) module=project ;;
    --walls|--fill|--scan|--draw|--singleton)
        module=project
        python3 -I -c '
import re, sys
from pathlib import Path
root = Path(sys.argv[1])
def require(lock, pair, label):
    if not lock.is_file() or not re.fullmatch(pair, lock.read_bytes()):
        sys.exit(f"reviewed Snapmaker {label} digests required")
require(root / "walls/walls.sha256", rb"[0-9a-f]{64}  observer\n[0-9a-f]{64}  walls\.wasm\n", "wall")
if sys.argv[2] in ("--fill", "--scan", "--draw", "--singleton"):
    require(root / "fill/fill.sha256", rb"[0-9a-f]{64}  fill-observer\n[0-9a-f]{64}  fill\.wasm\n", "fill")
if sys.argv[2] in ("--scan", "--draw", "--singleton"):
    require(root / "scan/scan.sha256", rb"[0-9a-f]{64}  scan-observer\n[0-9a-f]{64}  scan\.wasm\n", "scan")
if sys.argv[2] in ("--draw", "--singleton"):
    require(root / "draw/draw.sha256", rb"[0-9a-f]{64}  draw-observer\n[0-9a-f]{64}  draw\.wasm\n", "draw")
if sys.argv[2] == "--singleton":
    require(root / "singleton/singleton.sha256", rb"[0-9a-f]{64}  singleton\.wasm\n", "singleton")
' "$engine" "$1"
        ;;
    *) echo "usage: $0 [--factory|--pipeline|--project|--wasm|--walls-build|--walls|--fill-build|--fill|--scan-build|--scan|--draw-build|--draw|--singleton-build|--singleton]" >&2; exit 2 ;;
esac
stage=$(mktemp -d)
tag="snapmaker-reference:$(basename "$stage")"
probe="snapmaker-factory:$(basename "$stage")"
browser="snapmaker-browser:$(basename "$stage")"
trap '
    if test -s "$stage/image"; then docker image rm "$tag" >/dev/null; fi
    if test -s "$stage/probe"; then docker image rm "$probe" >/dev/null; fi
    if test -s "$stage/browser"; then docker image rm "$browser" >/dev/null; fi
    rm -rf "$stage"
' EXIT
trap 'exit 1' INT TERM

acquire() {
    if test -n "${SNAPMAKER_INPUTS:-}"; then
        cp "$SNAPMAKER_INPUTS/$1" "$stage/$1"
    else
        curl -fsSL --proto '=https' "$2" -o "$stage/$1"
    fi
}
acquire snap.tgz https://codeload.github.com/Snapmaker/OrcaSlicer/tar.gz/4e2cec3ab81a332c18b27d05e69ddbc63438189a
acquire profiles.tgz https://codeload.github.com/Snapmaker/snapmaker-profiles/tar.gz/655b5b7f1711d1aa64d5fd00e061ba76514b0e4c
python3 -B -m qualification.snapmaker.prepare "$stage"
cp qualification/snapmaker/capture.py qualification/snapmaker/diagnostics.py qualification/snapmaker/factory.py \
    qualification/snapmaker/pipeline.py qualification/snapmaker/project.py "$engine/factory/pins.json" "$stage/"
recipe="$engine/factory/Dockerfile"
source_target=$module
probe_mode=$module
browser_target=
if test "$module" != capture; then
    cp "$engine/factory/probe.cpp" "$engine/factory/build.sh" "$stage/"
    if test "$module" = factory; then
        cp "$engine/factory/CMakeLists.txt" "$stage/"
    else
        cp "$engine/pipeline/CMakeLists.txt" "$engine/pipeline/slice.cpp" "$engine/pipeline/project.cpp" "$stage/"
    fi
fi
case "${1:-}" in
    --wasm|--walls|--walls-build|--fill|--fill-build|--scan-build|--scan|--draw-build|--draw|--singleton-build|--singleton)
        browser_target=browser
        cp "$recipe" "$stage/Dockerfile"
        recipe="$stage/Dockerfile"
        mode=${1%-build}
        for part in wasm walls fill scan draw singleton; do
            cp -R "$engine/$part" "$stage/"
            cat "$engine/$part/Dockerfile" >> "$recipe"
            if test "$mode" = "--$part"; then break; fi
        done
        if test "$mode" != --wasm; then
            probe_mode=${mode#--}
            target=$probe_mode
            if test "$target" = walls; then target=wall; fi
            if test "$target" = singleton; then probe_mode=scan; fi
            source_target=${target}_project
            browser_target=${target}_browser
        fi
        if test "$mode" != "$1"; then
            docker build --progress=plain --target "${source_target%_project}_digests" --platform linux/arm64 \
                --iidfile "$stage/probe" -t "$probe" "$stage"
            exit 0
        fi
        ;;
esac
acquire vendor.AppImage https://github.com/Snapmaker/OrcaSlicer/releases/download/v2.4.3/Snapmaker_Orca_Linux_ubuntu_V2.4.3_x86_64.AppImage
docker build --platform linux/amd64 --iidfile "$stage/image" -t "$tag" -f "$engine/Dockerfile" "$stage"
input=/dev/null
if test "$module" != capture; then
    docker build --target "$source_target" --platform linux/arm64 --iidfile "$stage/probe" \
        -t "$probe" -f "$recipe" "$stage"
    input="$stage/settings.json"
    scratch=exec,size=1g
    if test "$module" = project; then scratch=noexec,size=64m; fi
    docker run --rm --pull never --platform linux/arm64 --network none --read-only \
        --cap-drop ALL --security-opt no-new-privileges --user 65534:65534 \
        --cpus 2 --memory 5g --memory-swap 5g --pids-limit 128 --ulimit core=0 \
        --tmpfs "/tmp:rw,nosuid,nodev,$scratch,mode=1777" \
        "$(cat "$stage/probe")" timeout -k 5 900 sh /probe/build.sh "$probe_mode" > "$input"
fi
for run in 1 2; do
    docker run -i --rm --pull never --platform linux/amd64 --network none --read-only \
        --cap-drop ALL --security-opt no-new-privileges --user 65534:65534 \
        --cpus 2 --memory 2g --memory-swap 2g --pids-limit 128 \
        --ulimit core=0 --ulimit fsize=8388608 \
        --tmpfs /tmp:rw,nosuid,nodev,noexec,size=64m,mode=1777 \
        "$(cat "$stage/image")" "qualification.snapmaker.$module" < "$input" > "$stage/$run.json"
    diff -u "$engine/native.json" "$stage/$run.json"
done
echo 'Snapmaker U1 release evidence reproduced twice (no-go)'
if test -n "$browser_target"; then
    mkdir "$stage/node_modules"
    cp -R node_modules/playwright-core "$stage/node_modules/"
    docker build --target "$browser_target" --platform linux/arm64 --iidfile "$stage/browser" -t "$browser" "$stage"
    python3 -I -c '
import base64, json, sys
from pathlib import Path

root = Path(sys.argv[1])
project = json.load(sys.stdin)["project"]
settings = json.loads(project["project.json"])
plates = {}
for name, path in (("original", "in/original.stl"), ("moved", "moved.stl")):
    gcode = project[name + ".gcode"]
    _, rest = gcode.split("; EXECUTABLE_BLOCK_START\n")
    body, _ = rest.split("; EXECUTABLE_BLOCK_END\n")
    lines = body.splitlines(keepends=True)
    plates[name] = {
        "stl": base64.b64encode((root / path).read_bytes()).decode(),
        "contours": project[name + ".contours.json"],
        "layers": json.loads(project[name + ".json"])["layers"],
        "markers": ["".join(lines[i:i+3]) for i, line in enumerate(lines) if line == ";LAYER_CHANGE\n"],
    }
job = {"first": settings["initial_layer_print_height"], "step": settings["layer_height"], "plates": plates}
if sys.argv[2] in ("--walls", "--fill", "--scan", "--draw"):
    for name, plate in plates.items():
        plate["walls"] = json.loads(project[name + ".walls.json"])
    job["widths"] = [settings[k] for k in ("initial_layer_line_width", "outer_wall_line_width",
        "inner_wall_line_width", "elefant_foot_compensation", "resolution")]
if sys.argv[2] in ("--fill", "--scan", "--draw"):
    for name, plate in plates.items():
        plate["domains"] = json.loads(project[name + ".fill.json"])
    job["fill"] = [settings[k] for k in ("internal_solid_infill_line_width",
        "infill_wall_overlap", "top_bottom_infill_wall_overlap")]
if sys.argv[2] in ("--scan", "--draw"):
    for name, plate in plates.items():
        plate["scan"] = json.loads(project[name + ".scan.json"])
    job["solid"] = {k: settings[k] for k in ("bottom_surface_pattern", "top_surface_pattern",
        "bottom_surface_density", "top_surface_density", "solid_infill_direction",
        "solid_infill_rotate_template", "top_surface_line_width", "enable_arc_fitting")}
if sys.argv[2] == "--draw":
    for name, plate in plates.items():
        plate["draw"] = {layer: project[f"{name}.draw-{layer}"] for layer in (0, 14)}
print(json.dumps(job))
' "$stage" "--$probe_mode" < "$input" > "$stage/plates.json"
    docker run -i --rm --pull never --platform linux/arm64 --network none --read-only \
        --cap-drop ALL --security-opt no-new-privileges --user pwuser \
        --cpus 1 --memory 1g --memory-swap 1g --pids-limit 128 --ulimit core=0 \
        --tmpfs /tmp:rw,nosuid,nodev,noexec,size=512m,mode=1777 \
        "$(cat "$stage/browser")" timeout -k 2 60 node browser.mjs "$1" < "$stage/plates.json"
fi
