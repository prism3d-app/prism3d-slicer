"""Build and run the untouched Prusa CLI in a disposable offline harness."""

import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

from .. import profiles
from ..stock.build import ARCHIVES

HERE = Path(__file__).resolve().parent
CGAL = "29acaeee5a76a95029fac23131bb1c3a4a75df9a0e7e43b465a1f32d0628f45d"
BOX = "6492ede3e3540b7cbcb50d44c4c332e7249fdb2dd914b11ed0361eb61c433cd3"


def stage(path):
    archives = {**ARCHIVES, "cgal.zip": "CGAL/cgal/zip/refs/tags/v5.6.2"}
    locks = dict((name, digest) for digest, name in
                 (line.split() for line in (HERE.parent / "inputs.sha256").read_text().splitlines()))
    locks["cgal.zip"] = CGAL
    cached = os.environ.get("PRUSA_REFERENCE_INPUTS")
    for name, upstream in archives.items():
        target = path / name
        if cached:
            shutil.copyfile(Path(cached) / name, target)
        else:
            subprocess.run([
                "curl", "-q", "-fLsS", "--proto", "=https", "--retry", "2", "--max-time", "180",
                "--max-filesize", str(256 << 20), f"https://codeload.github.com/{upstream}", "-o", target,
            ], check=True)
        with target.open("rb") as file:
            if hashlib.file_digest(file, "sha256").hexdigest() != locks[name]:
                raise ValueError(f"Unreviewed Prusa input: {name}")
    (path / "archives.sha256").write_text("".join(f"{locks[name]}  {name}\n" for name in archives))
    profiles.audit(profiles.catalog(path / "source.tgz"), profiles.STOCK[-1])
    for name in ("capture.py", "Dockerfile"):
        shutil.copyfile(HERE / name, path / name)
    shutil.copyfile("qualification/comparisons/native-orca/snapshot.sources", path / "snapshot.sources")
    fixture = subprocess.check_output([
        "node", "--input-type=module", "-e",
        'import { binaryStl, boxFixture } from "./qualification/resources/fixtures.mjs";'
        'process.stdout.write(binaryStl(boxFixture()));',
    ])
    if hashlib.sha256(fixture).hexdigest() != BOX:
        raise ValueError("Unexpected Prusa box fixture")
    (path / "box.stl").write_bytes(fixture)


def capture(path, env, arch, browser=None):
    tag = "prusa-reference:" + uuid.uuid4().hex
    try:
        image_id = path / "image"
        subprocess.run([
            "docker", "build", "--platform", f"linux/{arch}", "--iidfile", image_id, "--tag", tag, path,
        ], env=env, check=True, stdout=sys.stderr)
        image = image_id.read_text().strip()
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", image):
            raise ValueError("Missing native reference image ID")
        stdin = ["-i"] if browser is not None else []
        mode = ["--compare-sdk"] if browser is not None else []
        subprocess.run([
            "docker", "run", "--rm", *stdin, "--pull", "never", "--platform", f"linux/{arch}",
            "--network", "none", "--read-only", "--user", "65534:65534", "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges", "--ipc", "none", "--cgroupns", "private",
            "--cpus", "2", "--memory", "2g", "--memory-swap", "2g", "--pids-limit", "128",
            "--ulimit", "core=0", "--ulimit", "fsize=524288",
            "--tmpfs", "/tmp:rw,nosuid,nodev,noexec,size=64m,mode=1777", image, *mode,
        ], env=env, input=browser, check=True)
    finally:
        if image_id.exists():
            subprocess.run(["docker", "image", "rm", tag], env=env, check=True, stdout=sys.stderr)


def run():
    comparison = sys.argv[1:] == ["--compare-sdk"]
    if len(sys.argv) != 1 and not comparison:
        raise ValueError("The reference runs the fixed generic box; no arguments")
    env = dict(os.environ, DOCKER_HOST="unix:///var/run/docker.sock")
    for key in ("DOCKER_CONTEXT", "BUILDX_BUILDER"):
        env.pop(key, None)
    arch = subprocess.check_output(["sh", "tools/ci/native-platform.sh"], env=env, text=True).strip()
    # Keep raw results in this process and the comparison container only.
    browser = subprocess.check_output([
        "sh", "engines/prusaslicer/threaded/engine/run.sh", "--comparison-input",
    ], env=env) if comparison else None
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp)
        stage(path)
        capture(path, env, arch, browser)


if __name__ == "__main__":
    try:
        run()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f"Prusa native reference: {error}")
