"""Audit the pinned preset inputs independently of the native resolver."""

import configparser
import hashlib
import json
import sys
import tarfile
from pathlib import Path

COMMIT = "9d6d12461f0ac466fa3f923a266a6ba818ef464a"
CATALOG = "a6155d92471d3b0ae11bed051bb04a4c1157fd6b05fef22416eafd12bce9c839"

# Independent expectations for both the source audit and the native trace.
STOCK = (
    ("COREONEL", "Prusa CORE One L HF0.4 nozzle",
     "0.20mm SPEED @COREONEL HF0.4", "Prusament PLA @COREONE HF0.4"),
    ("MK4S", "Original Prusa MK4S HF0.4 nozzle",
     "0.20mm SPEED @MK4S HF0.4", "Prusament PLA @MK4S HF0.4"),
    ("MINIIS", "Original Prusa MINI & MINI+ Input Shaper",
     "0.20mm SPEED @MINIIS 0.4", "Prusament PLA @MINIIS"),
)


def catalog(archive: Path) -> configparser.ConfigParser:
    source_pin = Path(__file__).with_name("inputs.sha256").read_text().split()[0]
    with archive.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != source_pin:
            raise ValueError("source drift")
    with tarfile.open(archive) as source:
        name = f"PrusaSlicer-{COMMIT}/resources/profiles/PrusaResearch.ini"
        data = source.extractfile(name).read()
    if hashlib.sha256(data).hexdigest() != CATALOG:
        raise ValueError("profile drift")
    config = configparser.ConfigParser(interpolation=None, delimiters=("=",))
    config.optionxform = str
    config.read_string(data.decode())
    return config


def resolve(config, name, ancestors=()):
    """Only for these stock sections: simple semicolon lists and scalar probes."""
    if name in ancestors or name not in config:
        raise ValueError(f"invalid parent: {name}")
    section = dict(config[name])
    group = name.split(":")[0]
    ordered = []
    values = {}
    for parent in section.get("inherits", "").split(";"):
        if not parent.strip():
            continue
        chain, inherited = resolve(
            config, f"{group}:{parent.strip()}", (*ancestors, name)
        )
        ordered.extend(chain)
        values.update(inherited)
    ordered.append((name, section))
    values.update(section)
    return ordered, values


def audit(config, row):
    model, printer, process_id, filament_id = row
    machine, settings = resolve(config, "printer:" + printer)
    process, printing = resolve(config, "print:" + process_id)
    pla = settings["default_filament_profile"].strip('"')
    if model == "MK4S":
        # The named default is a parent whose condition excludes MK4S.
        if pla != "Prusament PLA @HF0.4":
            raise ValueError("review changed MK4S default")
    elif pla != filament_id:
        raise ValueError("review changed filament default")
    filament, material = resolve(config, "filament:" + filament_id)
    temperature = "220" if model == "MINIIS" else "230"
    if (
        settings["default_print_profile"],
        settings["printer_model"],
        settings["nozzle_diameter"],
        settings["binary_gcode"],
        printing["layer_height"],
        material["temperature"],
        material["bed_temperature"],
    ) != (process_id, model, "0.4", "1", "0.2", temperature, "60"):
        raise ValueError(f"unexpected stock configuration for {model}")
    identities = {}
    for chain in (machine, process, filament):
        encoded = json.dumps(chain, sort_keys=True, separators=(",", ":")).encode()
        identities[chain[-1][0]] = hashlib.sha256(encoded).hexdigest()
    return identities


if __name__ == "__main__":
    bundle = catalog(Path(sys.argv[1]))
    for row in STOCK:
        for name, digest in audit(bundle, row).items():
            print(digest, name)
