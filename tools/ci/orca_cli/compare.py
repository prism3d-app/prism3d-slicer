"""Compare the frozen U1 resolved settings, not the effective G-code block."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

from engines.orca.native import verify

# Raw bytes reported independently by both app reference architectures.
CLI = "58c34c7bc67d32819dd3e2f138b445f6a337145efd3caae0ea646afb29bb93bf"
LIMIT = 512 * 1024
Settings = dict[str, str | list[str]]


def read(path: Path, expected: str, label: str) -> Settings:
    with path.open("rb") as stream:
        data = stream.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError(f"{label} exceeds the reference output bound")
    digest = hashlib.sha256(data).hexdigest()
    if digest != expected:
        raise ValueError(f"Unexpected {label} SHA-256: {digest}")
    return json.loads(data)


def compare(native: Settings, cli: Settings) -> dict:
    common = native.keys() & cli.keys()
    changed = {
        key: {"native": native[key], "cli": cli[key]}
        for key in sorted(common)
        if native[key] != cli[key]
    }
    return {
        "equal": len(common) - len(changed),
        "nativeOnly": sorted(native.keys() - cli.keys()),
        "cliOnly": sorted(cli.keys() - native.keys()),
        "changed": changed,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native", type=Path)
    parser.add_argument("cli", type=Path)
    args = parser.parse_args()
    try:
        native = read(args.native, verify.SETTINGS, "native export")
        cli = read(args.cli, CLI, "CLI export")
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 2
    report = compare(native, cli)
    print(json.dumps(report, indent=2))
    return int(native != cli)


if __name__ == "__main__":
    sys.exit(main())
