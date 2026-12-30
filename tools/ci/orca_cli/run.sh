#!/bin/sh
# Run from the repository root. The release CLI gets no host mounts.
set -eu
app=${1:?Supply the path to a local Prism3D Git checkout}
case "$#:${2-}" in
    1:|2:--candidate|2:--wipe|2:--channel|2:--support|2:--tower) ;;
    *) echo "Usage: $0 APP [--candidate|--wipe|--channel|--support|--tower]" >&2; exit 2 ;;
esac
revision=e3ac339c77614f7a19626884f79b6149a4c77f83
case "$(uname -m)" in
    arm64|aarch64) ;;
    *) echo 'Requires an ARM64 host.' >&2; exit 2 ;;
esac
case "$(docker info --format '{{.Architecture}}:{{.CgroupVersion}}')" in
    arm64:2|aarch64:2) ;;
    *) echo 'Requires native ARM64 Docker with cgroup v2.' >&2; exit 2 ;;
esac

here=tools/ci/orca_cli
temp=$(mktemp -d)
image="prism3d-orca-cli-$(basename "$temp" | tr '[:upper:]' '[:lower:]')"
cleanup() {
    if [ -f "$temp/image.id" ]; then
        docker image rm "$image" >&2
    fi
    rm -rf "$temp"
}
trap cleanup EXIT

# Use only the historical commit, not the app's working tree or current branch.
mkdir -p "$temp/app"
git --no-replace-objects -C "$app" archive "$revision" -- \
    Cargo.toml Cargo.lock crates shared/http shared/home-assistant shared/snapshots \
    storage/service observations/service host/service apps/slicer/engine \
    apps/automations/service apps/printers/service apps/production/service \
    apps/projects/service apps/slicer/service apps/filament/service > "$temp/app.tar"
tar xf "$temp/app.tar" -C "$temp/app"
git --no-replace-objects -C "$app" show "$revision:docker/orca-proof.sources" > "$temp/orca-proof.sources"
git --no-replace-objects -C "$app" show "$revision:docker/orca-proof.Dockerfile" > "$temp/Dockerfile"
cat "$here/Dockerfile.append" >> "$temp/Dockerfile"
cp "$here/capture.rs" "$temp/"
cmp engines/orca/u1.sha256 "$temp/app/apps/slicer/service/src/orca/stock/u1.sha256"

mkdir -p target
out=$(mktemp -d "$PWD/target/orca-cli.XXXXXX")
echo "Local evidence: $out" >&2
{
    cat engines/orca/Dockerfile
    echo 'FROM comparison AS inputs'
    echo 'COPY --from=smoke /work/resources/profiles/ /profiles/'
} | docker buildx build --platform linux/arm64 --target inputs -f - \
    --output "type=local,dest=$temp/inputs" engines/orca
python3 -B engines/orca/native/verify.py "$temp/inputs"
cp "$temp/inputs/original.json" "$out/"
if [ "${2-}" = --support ] || [ "${2-}" = --tower ]; then
    mkdir "$out/mesh"
    python3 -B "$here/support/ledge.py" "$out/mesh/ledge.stl"
    sh "$here/candidate/build.sh" "$out" "$2"
    cp "$out/mesh/ledge.stl" "$temp/"
    echo 'COPY ledge.stl /ledge/box.stl' >> "$temp/Dockerfile"
elif [ "$#" = 2 ]; then
    sh "$here/candidate/build.sh" "$out" "$2"
    cp "$temp/inputs/moved.stl" "$out/channel/south.stl" "$out/channel/west.stl" "$temp/"
    cat >> "$temp/Dockerfile" <<'EOF'
COPY moved.stl /moved/box.stl
COPY south.stl /south/box.stl
COPY west.stl /west/box.stl
EOF
fi
docker buildx build --platform linux/arm64 --target capture --load \
    --iidfile "$temp/image.id" --tag "$image" "$temp"
capture() {
    docker run --rm --pull never --network none --read-only --cap-drop ALL \
        --security-opt no-new-privileges --cgroupns private --cpus 2 --memory 4g --pids-limit 128 \
        --tmpfs /run/slicer:size=256m,uid=10001,gid=10001,mode=0700,noexec,nosuid,nodev \
        --tmpfs /tmp:size=1g,mode=1777,noexec,nosuid,nodev \
        "$(cat "$temp/image.id")" "$@"
}
capture > "$out/u1.json"
ORCA_CLI="$out" python3 -B -m unittest -v tools.ci.orca_cli.evidence
if [ "${2-}" = --support ] || [ "${2-}" = --tower ]; then
    for fixture in unsupported tree supported dual; do
        capture "$fixture" > "$out/$fixture.cli.json"
    done
    ORCA_CLI="$out" python3 -B -m unittest -v tools.ci.orca_cli.support.evidence
    if [ "$2" = --tower ]; then
        ORCA_CLI="$out" python3 -B -m unittest -v tools.ci.orca_cli.tower.evidence
    fi
elif [ "$#" = 2 ]; then
    for fixture in original moved south west; do
        capture "$fixture" > "$out/$fixture.cli.json"
    done
    capture pair > "$out/pair.cli.json"
    ORCA_CLI="$out" python3 -B -m unittest -v tools.ci.orca_cli.candidate.evidence
fi
if [ "${2-}" = --wipe ] || [ "${2-}" = --channel ]; then
    ORCA_CLI="$out" python3 -B -m unittest -v tools.ci.orca_cli.wipe.evidence
fi
if [ "${2-}" = --channel ]; then
    ORCA_CLI="$out" python3 -B -m unittest -v tools.ci.orca_cli.channel.evidence
fi
