"""Collect and check local rebuild inputs for the frozen stock Orca experiment."""

import argparse
import hashlib
import io
import re
import shlex
import subprocess
import tarfile
from pathlib import Path

from engines.orca import inputs

ROOT = Path(__file__).resolve().parents[2]
ENGINE = "engines/orca"
PORT_CACHE = "/emsdk/upstream/emscripten/cache/ports"
RUNTIME = "emscripten-6.0.10-source.tar.gz"
RUNTIME_SHA256 = "8bdc75b1731e9dee3684fd33f383113b45c56bbef2375c0bfb3a2a03765d8607"
PORTS = {
    "zlib.3.2.tar.gz": (
        "b99a0b86c0ba9360ec7e78c4f1e43b1cbdf1e6936c8fa0f6835c0cd694a495a1",
        "https://github.com/madler/zlib/archive/refs/tags/v1.3.2.tar.gz",
    ),
    "libpng.6.58.tar.gz": (
        "8c9b05b675ca7301a458df2c2e46f26e1d41ff36b8863f8c33530bc58c2e6225",
        "https://storage.googleapis.com/webassembly/emscripten-ports/libpng-1.6.58.tar.gz",
    ),
}
BUILD_PORTS = "RUN bash engine/deps/build-deps.sh ports"
ADD = re.compile(r"ADD --checksum=sha256:([a-f0-9]{64}) https://\S+ ([\w.-]+)")


def notices() -> dict[str, str]:
    pins = subprocess.check_output(
        ["git", "show", "HEAD:tools/ci/orca_notices.sha256"], cwd=ROOT, text=True
    )
    records = {f"work/{name}": pin for name, pin in (inputs.MUON | inputs.ORCA).items()}
    for line in pins.splitlines():
        pin, name = line.split("  ", 1)
        if not re.fullmatch("[a-f0-9]{64}", pin) or name in records:
            raise ValueError(f"Invalid or duplicate notice pin: {name}")
        if (
            not name.startswith(("work/", "emsdk/", "usr/share/common-licenses/"))
            or ".." in Path(name).parts
        ):
            raise ValueError(f"Invalid notice path: {name}")
        records[name] = pin
    return records


def port_steps() -> list[str]:
    # This emsdk only reuses unpacked sources with a matching .emscripten_url.
    # Check the archives before creating those markers. Native also needs the tars.
    steps = []
    for name, (pin, url) in PORTS.items():
        port = name.partition(".")[0]
        steps += [
            f"COPY archives/{name} {PORT_CACHE}/{name}",
            (
                f"RUN --network=none cd {PORT_CACHE} && echo '{pin}  {name}' | sha256sum -c -"
                f" && mkdir {port} && tar xzf {name} -C {port}"
                f" && echo '{url}' > {port}/.emscripten_url"
            ),
        ]
    return [*steps, "RUN --network=none bash engine/deps/build-deps.sh ports"]


def replay(recipe: str) -> tuple[bytes, dict[str, str]]:
    """Change only acquisition in this specific Dockerfile, never the build or locks."""
    lines = []
    archives = {}
    for line in recipe.splitlines():
        if match := ADD.fullmatch(line):
            pin, name = match.groups()
            archives[name] = pin
            lines += [
                f"COPY archives/{name} {name}",
                f"RUN --network=none echo '{pin}  {name}' | sha256sum -c -",
            ]
        elif line == BUILD_PORTS:
            lines.extend(port_steps())
        else:
            lines.append(line)
    if len(archives) != 12 or recipe.splitlines().count(BUILD_PORTS) != 1:
        raise ValueError("Review changed Orca source acquisition")
    archives.update({name: pin for name, (pin, _) in PORTS.items()})
    return ("\n".join(lines) + "\n").encode(), archives


def local_files() -> dict[str, bytes]:
    # Use the reviewed revision, never a dirty build tree or staged additions.
    paths = [
        ENGINE,
        "LICENSE",
        "docs/orca-wasm-smoke.md",
        "docs/orca-source-offer.md",
        "docs/orca-license-review.md",
        "tools/ci/orca_relink",
    ]
    data = subprocess.check_output(["git", "archive", "HEAD", "--", *paths], cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        return {
            entry.name: archive.extractfile(entry).read()
            for entry in archive
            if entry.isfile()
        }


def inventory() -> tuple[dict[str, bytes], dict[str, str]]:
    files = local_files()
    recipe = files[f"{ENGINE}/Dockerfile"]
    if (
        hashlib.sha256(recipe).hexdigest()
        != "ceb8972477e96662012ec8293654131deb319b1ef4f283da2e38380ee4876d73"
    ):
        raise ValueError("Expected the frozen Orca Dockerfile")
    files[f"{ENGINE}/Dockerfile.local"], archives = replay(recipe.decode())
    pins = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    pins.update({f"{ENGINE}/archives/{name}": pin for name, pin in archives.items()})
    pins.update({f"notices/{name}": pin for name, pin in notices().items()})
    pins[f"runtime/{RUNTIME}"] = RUNTIME_SHA256
    files["SHA256SUMS"] = "".join(
        f"{pins[name]}  {name}\n" for name in sorted(pins)
    ).encode()
    pins["SHA256SUMS"] = hashlib.sha256(files["SHA256SUMS"]).hexdigest()
    return files, pins


def collect(directory: Path, files: dict[str, bytes]) -> None:
    directory.mkdir(parents=True)
    for name, data in files.items():
        path = directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    # Reuse the exact online dependency stage, including SDK-verified ports.
    recipe = files[f"{ENGINE}/Dockerfile"].decode()
    extra = [
        "FROM deps AS records",
        "RUN --network=none cd / && mkdir /notices && cp --parents "
        + shlex.join(notices())
        + " /notices/",
        # Include runtime sources and JS glue generators, not SDK caches or
        # prebuilt system libraries. Keep generated archive metadata stable.
        (
            "RUN --network=none cd /emsdk/upstream/emscripten && "
            "tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner "
            "--exclude=__pycache__ --exclude='*.pyc' -cf /tmp/source.tar "
            "AUTHORS LICENSE emscripten-revision.txt emscripten-version.txt "
            "system src tools third_party cmake *.py && gzip -n -6 /tmp/source.tar"
        ),
        "FROM scratch AS offer",
        "COPY --from=records /notices/ /notices/",
        f"COPY --from=records /tmp/source.tar.gz /runtime/{RUNTIME}",
        (
            f"COPY --from=deps /work/*.tar.gz /work/deps-src/*.tar.gz /work/deps-src/*.zip "
            f"{PORT_CACHE}/*.tar.gz /{ENGINE}/archives/"
        ),
    ]
    subprocess.run(
        [
            "docker",
            "buildx",
            "build",
            "--platform",
            "linux/arm64",
            "--target",
            "offer",
            "--output",
            "type=local,dest=.",
            "-f-",
            ENGINE,
        ],
        cwd=directory,
        input=recipe + "\n".join(extra) + "\n",
        text=True,
        check=True,
    )


def offer_files(directory: Path):
    if not directory.is_dir() or directory.is_symlink():
        raise ValueError("Expected a local offer directory")
    for path in directory.rglob("*"):
        name = path.relative_to(directory).as_posix()
        if path.is_symlink():
            raise ValueError(f"Unexpected link: {name}")
        if not path.is_dir():
            yield name, path


def check(directory: Path, pins: dict[str, str]) -> None:
    remaining = set(pins)
    for name, path in offer_files(directory):
        if name not in pins or not path.is_file():
            raise ValueError(f"Unexpected file: {name}")
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != pins[name]:
                raise ValueError(f"Source offer drift: {name}")
        remaining.remove(name)
    if remaining:
        raise ValueError(f"Missing: {sorted(remaining)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("collect", "check"))
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    files, pins = inventory()
    if args.action == "collect":
        collect(args.directory, files)
    check(args.directory, pins)
    print(f"Verified {len(pins)} files; SHA256SUMS: {pins['SHA256SUMS']}")
    print("Frozen experiment only; redistribution and qualification remain blocked.")


if __name__ == "__main__":
    main()
