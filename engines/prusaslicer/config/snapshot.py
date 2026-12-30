"""Build and select one diagnostic stock snapshot at a time, in memory only."""

import hashlib
import json
import sys
from pathlib import Path

from .. import profiles
from . import replay

HERE = Path(__file__).parent
MEASURED = json.loads((HERE / "measurements.json").read_bytes())
LIMIT = 32 * 1024
KEYS = 374
FORMATS = ("gcode", "bgcode")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def pins(path):
    return {name: sha for sha, name in (line.split() for line in path.read_text().splitlines())}


def provenance(bundle):
    # The source audit and each isolated native execution verify the actual
    # files against these locks. Bind the measurements to those same inputs.
    inputs = HERE.parent / "inputs.sha256"
    return {
        "distribution": {
            "repository": "https://github.com/prusa3d/PrusaSlicer",
            "release": "2.9.8",
            "commit": profiles.COMMIT,
        },
        "source": {
            "archiveSha256": pins(inputs)["source.tgz"],
            "inputsLockSha256": digest(inputs.read_bytes()),
        },
        "nativeBuild": {
            "platform": "linux/arm64",
            **pins(HERE.parent / "candidate.sha256"),
            **pins(HERE / "config-reference.sha256"),
        },
        "catalog": {
            "name": "PrusaResearch.ini",
            "version": bundle["vendor"]["config_version"],
            "sha256": profiles.CATALOG,
        },
    }


def verify_sources(bundle):
    if provenance(bundle) != MEASURED["provenance"]:
        raise ValueError("stock snapshot provenance drift")
    for row in profiles.STOCK:
        if profiles.audit(bundle, row) != MEASURED["rows"][row[0]]["chains"]:
            raise ValueError("stock inheritance drift")


def header(row, mode):
    if row not in profiles.STOCK or mode not in FORMATS:
        raise ValueError("unsupported stock selection")
    model, printer, process, filament = row
    reference = MEASURED["rows"][model]
    metadata = {
        "provenance": MEASURED["provenance"],
        "model": model,
        "nozzleMicrons": 400,
        "format": mode,
        "profiles": {"printer": printer, "print": process, "filament": [filament]},
        "chains": reference["chains"],
        "overrides": {},
        "overridesSha256": digest(b"{}"),
        "settingsBytes": reference["bytes"],
        "settingsSha256": reference[mode],
    }
    encoded = json.dumps(metadata, sort_keys=True, separators=(",", ":")).encode()
    return b"prusa-stock-v1\0" + len(encoded).to_bytes(4, "little") + encoded


def verify_settings(row, mode, data):
    reference = MEASURED["rows"][row[0]]
    if len(data) != reference["bytes"] or digest(data) != reference[mode]:
        raise ValueError("stock settings drift")
    reader = replay.Reader(data)
    options = reader.settings()
    if reader.offset != len(data) or len(options) != KEYS:
        raise ValueError("incomplete stock settings")
    replay.check_identity(options, tuple(value.encode() for value in row), mode == "bgcode")


def generate(row, mode, settings):
    prefix = header(row, mode)
    if len(prefix) + len(settings) > LIMIT:
        raise ValueError("stock snapshot overflow")
    verify_settings(row, mode, settings)
    return prefix + settings


def select(row, mode, snapshot):
    # Never take expected identities, lengths or digests from the candidate.
    expected = header(row, mode)
    if len(snapshot) > LIMIT or not snapshot.startswith(expected):
        raise ValueError("stock snapshot identity mismatch")
    settings = snapshot[len(expected):]
    verify_settings(row, mode, settings)
    return settings


def exercise(bundle, results, transfer=None):
    verify_sources(bundle)
    for row in profiles.STOCK:
        for mode in FORMATS:
            settings = results[row][mode]
            snapshot = generate(row, mode, settings)
            if select(row, mode, snapshot) != settings:
                raise ValueError("selected settings mismatch")
            if transfer is not None:
                # Two length-prefixed frames per row. Keep the original native
                # bytes separate: only the envelope may enter the worker.
                for frame in (snapshot, settings):
                    transfer.write(len(frame).to_bytes(4, "little"))
                    transfer.write(frame)
            print(f"stock snapshot {row[0]} {mode} bytes={len(snapshot)} "
                  f"snapshotSha256={digest(snapshot)}")


if __name__ == "__main__":
    try:
        archive, first, second = sys.argv[1:4]
        records = replay.compare(replay.read(first), replay.read(second))
        bundle = profiles.catalog(Path(archive))
        if sys.argv[4:] == ["--browser"]:
            with Path(first).with_name("transfer").open("xb") as transfer:
                exercise(bundle, records, transfer)
        elif len(sys.argv) == 4:
            exercise(bundle, records)
        else:
            raise ValueError("unexpected snapshot arguments")
    except ValueError as error:
        sys.exit(str(error))
