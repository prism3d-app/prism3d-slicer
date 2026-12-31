"""Compile pinned upstream objects only. Never run the objects or accept old planner locks."""

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .. import profiles


HERE = Path(__file__).resolve().parent
ARCHIVES = {
    "source.tgz": f"prusa3d/PrusaSlicer/tar.gz/{profiles.COMMIT}",
    "heatshrink.zip": "atomicobject/heatshrink/zip/refs/tags/v0.4.1",
    "bgcode.zip": "prusa3d/libbgcode/zip/167c8e19a26e74de42bbb3622480ee04a9420394",
    "nanosvg.zip": "fltk/nanosvg/zip/abcd277ea45e9098bed752cf9c6875b533c0892f",
}
CATALOG = "resources/profiles/PrusaResearch.ini"


def prepare(context):
    # Retain inputs.sha256 for snapshot provenance, but do not fetch Debian patches.
    pins = (HERE.parent / "inputs.sha256").read_text().splitlines()
    locks = {name: digest for digest, name in (line.split() for line in pins)}
    (context / "archives.sha256").write_text("".join(f"{locks[name]}  {name}\n" for name in ARCHIVES))
    for name, path in ARCHIVES.items():
        subprocess.run(["curl", "-fLsS", "--proto", "=https", f"https://codeload.github.com/{path}",
                        "-o", context / name], check=True, stdout=sys.stderr)
    bundle = profiles.catalog(context / "source.tgz")
    # Compare only the raw input chains, not settings measured by a modified resolver.
    rows = json.loads((HERE.parent / "config/measurements.json").read_text())["rows"]
    for row in profiles.STOCK:
        if profiles.audit(bundle, row) != rows[row[0]]["chains"]:
            raise ValueError(f"stock inheritance drift: {row[0]}")
    for name in ("Dockerfile", "compile.sh"):
        shutil.copyfile(HERE / name, context / name)
    return locks["source.tgz"]


def report(directory, source):
    inputs = f"{source}  source.tgz\n{profiles.CATALOG}  {CATALOG}\n"
    if (directory / "inputs.sha256").read_bytes() != inputs.encode():
        raise ValueError("upstream source or catalog drift")
    output = inputs
    for target, names in (
        ("native", ("toolchain.tsv", "upstream-native.o")),
        ("wasm", ("upstream-wasm.o",)),
    ):
        measured = (directory / f"{target}.sha256").read_bytes().decode("ascii")
        expected = "".join(r"[0-9a-f]{64}  " + re.escape(name) + "\n" for name in names)
        if not re.fullmatch(expected, measured):
            raise ValueError(f"invalid upstream {target} object report")
        output += measured
    return output


def build(arch):
    with tempfile.TemporaryDirectory() as tmp:
        context = Path(tmp)
        source = prepare(context)
        destination = context / "checksums"
        subprocess.run([
            "docker", "build", "--no-cache", "--progress=plain", "--platform", f"linux/{arch}",
            "--target", "upstream-identities", "--output", f"type=local,dest={destination}", context,
        ], check=True, stdout=sys.stderr)
        return report(destination, source)


if __name__ == "__main__":
    try:
        sys.stdout.write(build(sys.argv[1]))
    except subprocess.CalledProcessError as error:
        sys.exit(error.returncode)
