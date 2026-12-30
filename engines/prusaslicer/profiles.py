"""Audit the pinned preset inputs independently of the native resolver."""

import configparser
import hashlib
import json
import sys
import tarfile
from pathlib import Path

COMMIT = "9d6d12461f0ac466fa3f923a266a6ba818ef464a"
CATALOG = "a6155d92471d3b0ae11bed051bb04a4c1157fd6b05fef22416eafd12bce9c839"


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


def audit(config, printer, model, temperature):
    machine, settings = resolve(config, "printer:" + printer)
    process, printing = resolve(config, "print:" + settings["default_print_profile"])
    pla = settings["default_filament_profile"].strip('"')
    if model == "MK4S":
        # The named default is a parent whose condition excludes MK4S.
        if pla != "Prusament PLA @HF0.4":
            raise ValueError("review changed MK4S default")
        pla = "Prusament PLA @MK4S HF0.4"
    filament, material = resolve(config, "filament:" + pla)
    if (
        settings["printer_model"],
        settings["nozzle_diameter"],
        settings["binary_gcode"],
        printing["layer_height"],
        material["temperature"],
        material["bed_temperature"],
    ) != (model, "0.4", "1", "0.2", temperature, "60"):
        raise ValueError(f"unexpected stock configuration for {model}")
    for chain in (machine, process, filament):
        encoded = json.dumps(chain, sort_keys=True, separators=(",", ":")).encode()
        print(hashlib.sha256(encoded).hexdigest(), chain[-1][0])


if __name__ == "__main__":
    bundle = catalog(Path(sys.argv[1]))
    audit(bundle, "Prusa CORE One L HF0.4 nozzle", "COREONEL", "230")
    audit(bundle, "Original Prusa MK4S HF0.4 nozzle", "MK4S", "230")
    audit(bundle, "Original Prusa MINI & MINI+ Input Shaper", "MINIIS", "220")
