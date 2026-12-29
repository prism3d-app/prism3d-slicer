"""Stage only reviewed upstream profile inputs for the offline Orca proof."""

import hashlib
import json
from pathlib import Path

PINS = Path(__file__).with_name("u1.sha256")
INDEXES = {
    "Snapmaker.json": "e9d6d36d1e1094387c553e5fb9825fb125d508579304181537795fef1171aa92",
    "OrcaFilamentLibrary.json": "25a037cfaf27f5796a55cd2117c7e9cf87faef9727c67d11349708b41e46ecdf",
}


def check(data: bytes, digest: str, name: str) -> bytes:
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Unexpected upstream Orca input digest: {name}")
    return data


def project_index(name: str, data: bytes, files: frozenset[str]) -> bytes:
    index = json.loads(data)
    vendor = Path(name).stem
    for key in index:
        if key.endswith("_list"):
            index[key] = [entry for entry in index[key] if f"{vendor}/{entry['sub_path']}" in files]
    return (json.dumps(index, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def stage(directory: Path, *, source: Path) -> None:
    """Select only the reviewed U1 files from the verified upstream archive."""
    pins = {name: digest for digest, name in (line.split("  ", 1) for line in PINS.read_text().splitlines() if line)}
    for name, digest in pins.items():
        upstream = INDEXES.get(name, digest)
        data = check((source / name).read_bytes(), upstream, name)
        if name in INDEXES:
            data = project_index(name, data, frozenset(pins))
            check(data, digest, name)
        file = directory / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)


if __name__ == "__main__":
    stage(Path("resources/profiles"), source=Path("orca/resources/profiles"))
