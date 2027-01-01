"""Capture the fixed #22 fixture with the official Linux Orca CLI, not an SDK adapter."""

import hashlib
import io
import json
import os
import platform
import re
import resource
import stat
import subprocess
import sys
import tarfile
import tempfile
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path

RELEASE = "v2.5.5"
COMMIT = "3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a"
SOURCE_URL = f"https://codeload.github.com/OrcaSlicer/OrcaSlicer/tar.gz/{COMMIT}"
# Same upstream source archive as engines/orca/Dockerfile; no browser-build output.
SOURCE_SHA = "8c0c649bae39cabcba78e89a1b639043bcd1f4b70e363eb17ce3724ef1a5602c"
BOX_SHA = "6492ede3e3540b7cbcb50d44c4c332e7249fdb2dd914b11ed0361eb61c433cd3"
BED = "High Temp Plate"
APP = Path("/app")
BOX = Path("/in/box.stl")
ELF = Path("bin/orca-slicer")
PYTHON_LIB = "lib/python/lib/libpython3.12.so.1.0"
PROFILES = "resources/profiles"
CATALOGS = ("Custom.json", "Custom", "OrcaFilamentLibrary.json", "OrcaFilamentLibrary",
            "BBL/cli_config.json")
# Record the original chains for provenance; never combine their settings here.
CHAINS = (
    ("Custom/machine/fdm_machine_common.json",
     "Custom/machine/MyMarlin 0.4 nozzle.json"),
    ("Custom/process/fdm_process_common.json",
     "Custom/process/fdm_process_marlin_common.json",
     "Custom/process/0.20mm Standard @MyMarlin.json"),
    ("OrcaFilamentLibrary/filament/base/fdm_filament_common.json",
     "OrcaFilamentLibrary/filament/base/fdm_filament_pla.json",
     "OrcaFilamentLibrary/filament/Generic PLA @System.json"),
)
PRESET_INPUTS = ("Custom.json", "OrcaFilamentLibrary.json", "BBL/cli_config.json",
                 *(name for chain in CHAINS for name in chain))


@dataclass(frozen=True)
class Asset:
    id: int
    suffix: str
    size: int
    sha256: str
    offset: int
    machine: str
    elf_machine: int
    elf_sha256: str
    loader: str

    @property
    def url(self) -> str:
        return ("https://github.com/OrcaSlicer/OrcaSlicer/releases/download/"
                f"{RELEASE}/OrcaSlicer_Linux_AppImage_Ubuntu2404{self.suffix}_V2.5.5.AppImage")


# The direct ELF identities also match the prior Orca proof extraction recipe.
ASSETS = {
    "amd64": Asset(952160191, "", 202275320,
                   "9b54233d2d9bea7f670a5a80db4b4c27c8368e9f07950832caf476ea811586d6",
                   944632, "x86_64", 62,
                   "5f27be4dc9acec221933c8b96061164b14c60a9b440fcc8bbe9083db90bd82c4",
                   "/lib64/ld-linux-x86-64.so.2"),
    "arm64": Asset(952160190, "_aarch64", 197986824,
                   "7ab490c9a528a418dfbc894c34e933bf6d0678f3277bfc2f313d81507b1c1367",
                   936456, "aarch64", 183,
                   "f75199256a7be00bd3c318b6fac80d44294090ea818058b5378b1f46c183a74d",
                   "/lib/ld-linux-aarch64.so.1"),
}


def host_arch() -> str:
    if platform.system() == "Linux":
        for arch, asset in ASSETS.items():
            if platform.machine() == asset.machine:
                return arch
    raise ValueError("Expected native Linux AMD64 or ARM64")


def inputs(arch: str) -> dict:
    asset = ASSETS[arch]
    return {
        "distribution": "OrcaSlicer", "release": RELEASE, "commit": COMMIT, "platform": f"linux/{arch}",
        "appImage": {"id": asset.id, "url": asset.url, "bytes": asset.size, "sha256": asset.sha256},
        "executableSha256": asset.elf_sha256,
        "source": {"url": SOURCE_URL, "sha256": SOURCE_SHA},
        "fixture": {"name": "box.stl", "bytes": 684, "sha256": BOX_SHA},
        "bed": BED, "profileChains": CHAINS,
    }


def regular(path: Path):
    # Check the opened object and never block on a FIFO or follow a symlink.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise ValueError(f"Not a regular file: {path}")
    return os.fdopen(fd, "rb")


def verify(path: Path, sha: str, *, cap: int, size: int | None = None, copy: Path | None = None):
    """Hash bounded bytes, optionally staging that same stream into a fresh context."""
    with regular(path) as src:
        length = os.fstat(src.fileno()).st_size
        if not 0 < length <= cap or (size is not None and length != size):
            raise ValueError(f"Unexpected length: {path}")
        with copy.open("xb") if copy is not None else nullcontext() as dst:
            hash_stream(src, dst, path, length, sha)


def hash_stream(src, dst, path, length, expected):
    digest = hashlib.sha256()
    count = 0
    while chunk := src.read(1024 * 1024):
        count += len(chunk)
        if count > length:
            raise ValueError(f"File grew during verification: {path}")
        digest.update(chunk)
        if dst is not None:
            dst.write(chunk)
    if count != length or digest.hexdigest() != expected:
        raise ValueError(f"SHA-256 mismatch: {path}")


def check_elf(path: Path, asset: Asset, *, appimage: bool = False):
    with regular(path) as src:
        header = src.read(64)
        if (not header.startswith(b"\x7fELF\x02\x01\x01") or len(header) != 64
                or int.from_bytes(header[18:20], "little") != asset.elf_machine):
            raise ValueError(f"Unexpected native ELF: {path}")
        if appimage:
            src.seek(asset.offset)
            if header[8:11] != b"AI\x02" or src.read(4) != b"hsqs":
                raise ValueError(f"Unexpected Type 2 AppImage layout: {path}")
        elif not os.fstat(src.fileno()).st_mode & 0o111:
            raise ValueError(f"Not executable: {path}")


def check_executable(app: Path, asset: Asset):
    verify(app / ELF, asset.elf_sha256, cap=256 << 20)
    check_elf(app / ELF, asset)


def archive_inputs(arch: str, image: Path, source: Path, stage: Path | None = None):
    asset = ASSETS[arch]
    verify(image, asset.sha256, cap=asset.size, size=asset.size,
           copy=stage / "vendor.AppImage" if stage else None)
    verify(source, SOURCE_SHA, cap=1 << 30, copy=stage / "source.tar.gz" if stage else None)


def extract(arch: str, image: Path, source: Path, app: Path):
    if arch != host_arch():
        raise ValueError("Builder and target architectures differ")
    asset = ASSETS[arch]
    archive_inputs(arch, image, source)
    check_elf(image, asset, appimage=True)
    # Parse only pinned bytes, never AppRun, FUSE, or the AppImage runtime.
    subprocess.run(["unsquashfs", "-processors", "2", "-no-xattrs", "-no-wildcards",
                    "-o", str(asset.offset), "-d", str(app), str(image), str(ELF), PYTHON_LIB],
                   check=True)
    check_executable(app, asset)
    # Linux releases can prune the JSONs when generating .opc caches. Use the
    # original, whole vendor trees and sibling manifests from the pinned tag.
    subprocess.run(["tar", "-xzf", str(source), "-C", str(app), "--strip-components=1",
                    "--no-same-owner", "--no-same-permissions", "--",
                    *(f"OrcaSlicer-{COMMIT}/{PROFILES}/{name}" for name in CATALOGS)], check=True)
    for path in app.rglob("*"):
        mode = path.lstat().st_mode
        if not (stat.S_ISREG(mode) or stat.S_ISDIR(mode)):
            raise ValueError(f"Unexpected archive entry type: {path}")
    for rel in PRESET_INPUTS:
        if not (app / PROFILES / rel).is_file():
            raise ValueError(f"Missing original preset input: {rel}")


def command(app: Path, box: Path, data: Path, out: Path) -> list[str]:
    machine, process, filament = (str(app / PROFILES / chain[-1]) for chain in CHAINS)
    return [
        str(app / ELF), "--datadir", str(data), "--outputdir", str(out),
        "--load-settings", f"{machine};{process}", "--load-filaments", filament,
        "--curr-bed-type", BED, "--arrange", "0", "--orient", "0",
        "--logfile", str(out / "engine.log"),
        "--export-settings", str(out / "settings.json"), "--slice", "1", "--", str(box),
    ]


def read_output(path: Path, cap: int, *, empty: bool = False) -> bytes:
    with regular(path) as src:
        data = src.read(cap + 1)
    if len(data) > cap or (not data and not empty):
        raise ValueError(f"Missing or oversized CLI output: {path.name}")
    return data


def completed_plate(receipt):
    result = json.loads(receipt)
    plates = result.get("sliced_plates") if isinstance(result, dict) else None
    if (not isinstance(plates, list) or len(plates) != 1 or not isinstance(plates[0], dict)
            or any(type(value) is not int or value != expected for value, expected in
                   ((result.get("return_code"), 0), (plates[0].get("id"), 1),
                    (plates[0].get("triangle_count"), 12)))):
        raise ValueError("CLI did not report a completed plate 1 for the box")
    return result, plates[0]


def warning_evidence(result, plate, log):
    warnings = result.get("warnings")
    if (not isinstance(plate.get("warning_message"), str) or not isinstance(warnings, list)
            or any(not isinstance(w, dict) or not isinstance(w.get("class"), str) or not w["class"]
                   for w in warnings)):
        raise ValueError("CLI warning receipt is missing or malformed")
    return {
        "structuredWarnings": warnings,
        "plateWarning": plate["warning_message"],
        # The raw log is retained because formatted warning lines are not an exhaustive channel.
        "diagnosticLines": [
            line for line in log.decode("utf-8", errors="replace").splitlines()
            if re.search(r"\b(?:warn(?:ing)?|error|fatal)\b", line, flags=re.I)
        ],
    }


def effective_configuration(gcode):
    # Preserve the exact config block and the whole export, including comments
    # and timestamps. Check completion, not agreement with another run.
    exec_start, exec_end, conf_start, conf_end = (
        b"; " + key + b"\n" for key in
        (b"EXECUTABLE_BLOCK_START", b"EXECUTABLE_BLOCK_END", b"CONFIG_BLOCK_START", b"CONFIG_BLOCK_END")
    )
    if (not gcode.endswith(b"\n") or not re.search(rb"(?m)^; generated by OrcaSlicer 2\.5\.5 on ", gcode)
            or any(gcode.count(marker) != 1 for marker in (exec_start, exec_end, conf_start, conf_end))):
        raise ValueError("Missing Orca release header or complete G-code blocks")
    a, b, c, d = (gcode.index(marker) for marker in (exec_start, exec_end, conf_start, conf_end))
    if not a < b < c < d or b";LAYER_CHANGE\n" not in gcode[a:b]:
        raise ValueError("Missing executable layers or out-of-order G-code blocks")
    effective = gcode[c:d + len(conf_end)]
    if f"; curr_bed_type = {BED}\n".encode() not in effective.splitlines(keepends=True):
        raise ValueError("G-code config does not report the requested bed")
    return effective


def observe(settings: bytes, receipt: bytes, gcode: bytes, log: bytes) -> tuple[bytes, dict]:
    config = json.loads(settings)
    if not isinstance(config, dict) or config.get("curr_bed_type") != BED:
        raise ValueError("CLI settings do not report the requested bed")
    result, plate = completed_plate(receipt)
    return effective_configuration(gcode), warning_evidence(result, plate, log)


def write_capture(files: dict[str, bytes], dest):
    with tarfile.open(fileobj=dest, mode="w|") as archive:
        for name, data in files.items():
            entry = tarfile.TarInfo(name)
            entry.mode, entry.size = 0o600, len(data)
            archive.addfile(entry, io.BytesIO(data))


def check_isolation():
    status = dict(line.split(":\t", 1) for line in Path("/proc/self/status").read_text().splitlines()
                  if ":\t" in line)
    if (os.geteuid() != 65534 or status.get("NoNewPrivs") != "1" or status.get("Seccomp") != "2"
            or status.get("CapEff") != "0000000000000000"):
        raise ValueError("Expected non-root Docker isolation with seccomp and no privileges")
    interfaces = {line.partition(":")[0].strip()
                  for line in Path("/proc/net/dev").read_text().splitlines()[2:]}
    if interfaces != {"lo"} or not os.statvfs(APP).f_flag & os.ST_RDONLY:
        raise ValueError("Expected no network interface other than loopback and a read-only image")


def check_scratch_limits():
    scratch_fs = os.statvfs("/tmp")
    scratch_flags = os.ST_NOEXEC | os.ST_NODEV | os.ST_NOSUID
    if ((scratch_fs.f_flag & scratch_flags) != scratch_flags
            or scratch_fs.f_blocks * scratch_fs.f_frsize > (64 << 20)
            or not 0 < resource.getrlimit(resource.RLIMIT_FSIZE)[1] <= (2 << 20)):
        raise ValueError("Expected restricted scratch and file size limits")


def capture_log(scratch, out):
    # The official CLI attaches a file sink after startup. Preserve both
    # channels within the same cap; never turn silence on stdout into a pass.
    console = read_output(scratch / "cli.log", 1 << 20, empty=True)
    engine = out / "engine.log"
    if not engine.exists():
        return console
    return console + b"\n" + read_output(engine, (1 << 20) - 1, empty=True)


def capture():
    arch = host_arch()
    asset = ASSETS[arch]
    check_isolation()
    check_scratch_limits()
    check_executable(APP, asset)
    verify(BOX, BOX_SHA, size=684, cap=684)
    evidence = inputs(arch)
    evidence["presetInputsSha256"] = {
        name: hashlib.sha256(read_output(APP / PROFILES / name, 2 << 20)).hexdigest()
        for name in PRESET_INPUTS
    }
    with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
        scratch = Path(tmp)
        home, data, out = (scratch / name for name in ("home", "data", "out"))
        for path in (home, data, out):
            path.mkdir()
        env = {"HOME": str(home), "TMPDIR": tmp, "APPDIR": str(APP), "LC_ALL": "C", "PATH": "/usr/bin:/bin"}
        args = command(APP, BOX, data, out)
        for name, cmd, cwd in (("loader.txt", [asset.loader, "--list", str(APP / ELF)], APP),
                               ("cli.log", args, out)):
            with (scratch / name).open("wb") as log:
                proc = subprocess.run(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                      stdout=log, stderr=subprocess.STDOUT)
            if proc.returncode:
                # No evidence tar on refusal; show only a bounded tail of the diagnostic.
                sys.stderr.buffer.write(read_output(scratch / name, 2 << 20, empty=True)[-8192:])
                raise ValueError(f"{name}: subprocess exited with status {proc.returncode}")
        files = {"settings.json": read_output(out / "settings.json", 512 << 10),
                 "result.json": read_output(out / "result.json", 64 << 10),
                 "plate_1.gcode": read_output(out / "plate_1.gcode", 2 << 20),
                 "cli.log": capture_log(scratch, out),
                 "loader.txt": read_output(scratch / "loader.txt", 64 << 10)}
        effective, diagnostics = observe(*(files[name] for name in
                                           ("settings.json", "result.json", "plate_1.gcode", "cli.log")))
        files["effective-config.gcode-comments"] = effective
        evidence.update(diagnostics, argv=args, kernel=platform.release(), status="captured-not-compared")
        files["evidence.json"] = (json.dumps(evidence, indent=2) + "\n").encode()
        write_capture(files, sys.stdout.buffer)


if __name__ == "__main__":
    try:
        match sys.argv[1:]:
            case ["stage", directory, *archives] if len(archives) in (0, 2):
                arch = host_arch()
                stage = Path(directory)
                verify(stage / "box.stl", BOX_SHA, size=684, cap=684)
                if archives:
                    archive_inputs(arch, *map(Path, archives), stage=stage)
                else:
                    print(json.dumps(inputs(arch), indent=2))
            case ["extract", arch, image, source, directory]:
                extract(arch, Path(image), Path(source), Path(directory))
            case ["capture"]:
                capture()
            case _:
                raise ValueError("Use the fixed native-orca/run.sh runner")
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f"native Orca reference: {error}")
