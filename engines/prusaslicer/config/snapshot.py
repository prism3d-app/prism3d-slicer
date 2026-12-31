"""Build and select one diagnostic stock snapshot at a time, in memory only."""

import hashlib
import json
import sys
from pathlib import Path

from .. import profiles
from . import replay

HERE = Path(__file__).parent
MEASURED = json.loads((HERE / "measurements.json").read_bytes())
SNAPSHOTS = json.loads((HERE / "snapshots.json").read_bytes())
LIMIT = 32 * 1024
KEYS = 374
FORMATS = ("gcode", "bgcode")
# #195, jobs 163697765434 and 163697815363. Hash all 36 ordered rows,
# including model, format, key, slot, byte count, digest and each final LF.
TEMPLATE_SHA256 = "6fcbe825af3ab0e6a90d8eb7ee08abfd09030d32e73d3c0f0564d0b051a24711"
# Only the six fields under review for these single-filament selections.
TEMPLATES = {
    "start_gcode": replay.STRING,
    "end_gcode": replay.STRING,
    "start_filament_gcode": replay.VECTOR | replay.STRING,
    "end_filament_gcode": replay.VECTOR | replay.STRING,
    "before_layer_gcode": replay.STRING,
    "layer_gcode": replay.STRING,
}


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
    return options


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
    return settings, verify_settings(row, mode, settings)


def template_fingerprint(key, tag, record):
    # Read only verified typed options. Keep bytes opaque: no decoding,
    # unescaping, trimming, or inclusion of the record's framing words.
    reader = replay.Reader(record)
    if reader.word() != tag or reader.flag():
        raise ValueError(f"unexpected stock template type for {key}")
    if tag & replay.VECTOR and reader.word() != 1:
        raise ValueError(f"expected one filament slot for {key}")
    if reader.flag():
        raise ValueError(f"nil stock template {key}")
    value = reader.text()
    if reader.offset != len(record):
        raise ValueError(f"trailing stock template data for {key}")
    return len(value), digest(value)


def template_inventory(model, mode, options):
    for key, tag in TEMPLATES.items():
        if key not in options:
            raise ValueError(f"missing stock template {key}")
        size, checksum = template_fingerprint(key, tag, options[key])
        slot = "0" if tag & replay.VECTOR else "scalar"
        yield (f"stock template {model} {mode} key={key} slot={slot} "
               f"bytes={size} sha256={checksum}")


def write_pair(transfer, snapshot, settings):
    # Keep the native control separate: only the envelope enters the worker.
    for frame in (snapshot, settings):
        transfer.write(len(frame).to_bytes(4, "little"))
        transfer.write(frame)


def checked_selection(row, mode, settings):
    packet = generate(row, mode, settings)
    checksum = digest(packet)
    if checksum != SNAPSHOTS[row[0]][mode]:
        raise ValueError("stock snapshot digest mismatch")
    selected, options = select(row, mode, packet)
    if selected != settings:
        raise ValueError("selected settings mismatch")
    print(f"stock snapshot {row[0]} {mode} bytes={len(packet)} "
          f"snapshotSha256={checksum}")
    return packet, options


def exercise(bundle, results, transfer=None):
    verify_sources(bundle)
    inventory = []
    frames = []
    for row in profiles.STOCK:
        for mode in FORMATS:
            settings = results[row][mode]
            packet, options = checked_selection(row, mode, settings)
            inventory.extend(template_inventory(row[0], mode, options))
            if transfer is not None:
                # Six bounded envelopes; retain the exact verified bytes.
                frames.append((packet, settings))
    # A new payload or envelope lock cannot implicitly approve new fields.
    manifest = "\n".join(inventory) + "\n"
    if digest(manifest.encode("ascii")) != TEMPLATE_SHA256:
        raise ValueError("stock template inventory drift")
    if transfer is None:
        print(manifest, end="")
    else:
        for packet, settings in frames:
            write_pair(transfer, packet, settings)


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
