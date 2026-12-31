"""Identify inputs without mixing historical experiment recipes into current builds."""

import json
from pathlib import Path

from .gate import sha

ENGINE = Path("engines/orca")
CLI = Path("tools/ci/orca_cli")
DRIVER = "Chromium 161.0.8219.4"
UPSTREAM = "3c88cf761ea11187b6b7fb48b2e0dd85ddf8a49a"


def pins(path: Path) -> dict[str, str]:
    return {
        name: digest
        for digest, name in (
            line.split("  ", 1) for line in path.read_text().splitlines() if line
        )
    }


def files(*paths: Path) -> dict[str, str]:
    return {str(path): sha(path.read_bytes()) for path in paths}


def identity(manifest: dict) -> str:
    return sha(json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode())
