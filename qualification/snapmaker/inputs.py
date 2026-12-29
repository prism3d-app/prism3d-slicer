"""Read pinned archives as data only. Never extract, install or run the release."""

import hashlib
import io
import lzma
import re
import tarfile
from pathlib import Path

from engines.orca import profiles as orca

ENGINES = Path(__file__).resolve().parents[2] / "engines"
SNAP = "4e2cec3ab81a332c18b27d05e69ddbc63438189a"
PROFILES = "655b5b7f1711d1aa64d5fd00e061ba76514b0e4c"
STOCK = "3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a"
ARCHIVES = {
    "snap.tgz": (
        170348528,
        "0b7d4c3a41cf9f9b93fc65bcb4caca6fe9342d7b183bad6a53e1aae954a68432",
    ),
    "profiles.tgz": (
        101529,
        "ec5597627430561843e74b7163c57d5c87ee4c59121f41e78123db68afafc562",
    ),
    "stock.tgz": (
        131885873,
        "8c0c649bae39cabcba78e89a1b639043bcd1f4b70e363eb17ce3724ef1a5602c",
    ),
    "release.flatpak": (
        111981184,
        "f3f5864341a6495da94ffecfe4ee01d544043a9af50e4bf350771df6de2686b7",
    ),
}
ENTRYPOINT = "scripts/flatpak/entrypoint"
DEPS = ("Boost", "CGAL", "Cereal", "GMP", "MPFR", "NLopt", "OpenCV", "OpenSSL", "TBB")


def checked(path: Path, pin: tuple[int, str]) -> bytes:
    size, digest = pin
    if path.stat().st_size != size:
        raise ValueError(f"Unexpected size: {path}")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Unexpected SHA-256: {path}")
    return data


def members(root: Path, name: str, revision: str, paths: set[str]) -> dict[str, bytes]:
    data = checked(root / name, ARCHIVES[name])
    files = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r|gz") as archive:
        for item in archive:
            path = item.name.partition("/")[2]
            if path in paths and item.isfile():
                files[path] = archive.extractfile(item).read()
        if archive.pax_headers.get("comment") != revision or files.keys() != paths:
            raise ValueError(
                f"Wrong revision or missing inputs in {name}: {paths - files.keys()}"
            )
    return files


def manifest(path: str) -> dict[str, str]:
    rows = (ENGINES / path).read_text().splitlines()
    pairs = (row.split("  ", 1) for row in rows if row)
    return {name: sha for sha, name in pairs}


def presets(
    files: dict[str, bytes], pins: dict[str, str], prefix: str = ""
) -> dict[str, bytes]:
    selected = {}
    for name, digest in pins.items():
        data = files[prefix + name]
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Unexpected preset: {name}")
        selected[name] = data
    return selected


def check_payload(bundle: bytes, required: dict[str, bytes]) -> None:
    # Specific to this digest: inline XZ parts, not a general OSTree reader.
    # Byte presence says nothing about installed paths or code provenance.
    missing = set(required)
    for part in re.finditer(b"\xfd7zXZ\x00", bundle):
        decoder = lzma.LZMADecompressor(memlimit=128 << 20)
        data = decoder.decompress(
            memoryview(bundle)[part.start() :], max_length=96 << 20
        )
        if not decoder.eof:
            raise ValueError("Oversized or truncated Flatpak part")
        missing = {name for name in missing if required[name] not in data}
    if missing:
        raise ValueError(f"Missing release bytes: {sorted(missing)}")


def recipe_hash(data: bytes) -> str:
    match = re.search(rb"URL_HASH\s+SHA256=([0-9a-fA-F]{64})", data)
    if not match:
        raise ValueError("Expected SHA-256 in Snapmaker dependency recipe")
    return match.group(1).decode().lower()


def snapmaker(root: Path) -> tuple[dict[str, bytes], dict]:
    pins = manifest("snapmaker-orca/u1.sha256")
    profiles = presets(members(root, "profiles.tgz", PROFILES, set(pins)), pins)
    deps = {dep: f"deps/{dep}/{dep}.cmake" for dep in DEPS}
    paths = {
        "version.inc",
        "src/libslic3r/utils.cpp",
        "LICENSE.txt",
        ENTRYPOINT,
        *deps.values(),
    }
    source = members(root, "snap.tgz", SNAP, paths)
    if (
        b'set(Snapmaker_VERSION "2.4.3")' not in source["version.inc"]
        or b'return std::string("Snapmaker Orca ") + Snapmaker_VERSION;'
        not in source["src/libslic3r/utils.cpp"]
    ):
        raise ValueError("Unexpected Snapmaker generator")
    bundle = checked(root / "release.flatpak", ARCHIVES["release.flatpak"])
    check_payload(
        bundle, profiles | {key: source[key] for key in ("LICENSE.txt", ENTRYPOINT)}
    )
    # Only the verified asset's plaintext application metadata, not its command.
    metadata = bundle.split(b"[Application]\n", 1)[1].split(b"\0", 1)[0].decode()
    return profiles, {
        "flatpak": metadata.split("\n[Session Bus Policy]", 1)[0].splitlines(),
        "sha256": ARCHIVES["release.flatpak"][1],
        "matchingProfilePayloads": len(profiles),
        "licenseSha256": hashlib.sha256(source["LICENSE.txt"]).hexdigest(),
        "dependencyRecipePins": {
            dep: recipe_hash(source[path]) for dep, path in deps.items()
        },
    }


def stock(root: Path) -> dict[str, bytes]:
    pins = manifest("orca/u1.sha256")
    prefix = "resources/profiles/"
    files = members(root, "stock.tgz", STOCK, {prefix + path for path in pins})
    for name, digest in orca.INDEXES.items():
        raw = orca.check(files[prefix + name], digest, name)
        files[prefix + name] = orca.project_index(name, raw, frozenset(pins))
    return presets(files, pins, prefix)


def stock_worker(root: Path) -> str:
    pins = manifest("orca/browser.sha256")
    glue = root / "stock/browser.mjs"
    module = root / "stock/browser.wasm"
    orca.check(glue.read_bytes(), pins[glue.name], glue.name)
    orca.check(module.read_bytes(), pins[module.name], module.name)
    return pins["browser.wasm"]
