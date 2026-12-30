"""Inspect only the source probe's three synthetic outputs, inside /tmp."""

import json
from pathlib import Path
from zipfile import ZipFile

from compare import check_source_project, compare_walls
from evidence import COMMANDS, check_plate, require


def inspect_source(factory, name, mode, model):
    path = Path(name + ".3mf")
    require(0 < path.stat().st_size <= 512 * 1024, "Source archive size")
    require(not Path(name + ".work").exists(), "Model scratch not removed")
    native = factory[name]
    gcode = Path(name + ".gcode").read_bytes()
    with ZipFile(path) as archive:
        report = check_plate(archive, mode, model, native, gcode, from_core=True)
        check_source_project(
            native, json.loads(archive.read("Metadata/project_settings.config"))
        )
    report["matchedWallBounds"] = compare_walls(
        factory[name + "_walls"], gcode.decode(), native["extruder_offset"]
    )
    report["matchesReleaseCommands"] = report["commands"] == COMMANDS[mode]
    print(name, "blocked", json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    settings = json.loads(Path("settings").read_bytes())
    inspect_source(settings, "P1S", "source", "C12")
    inspect_source(settings, "H3C", "single", "N10")
    inspect_source(settings, "pair", "pair", "N10")
