"""Compare two fixed ARM64 source slices to independent x86-64 CLI invocations."""

import json
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

from . import capture, factory

SOURCE_SHA = {
    "original": "195920363d3dbcd6965a8b00203ba0274429ae3613429264dc8d0b4e42b5df8e",
    "moved": "0c1f632817ef5f11306eec8f1111f8ee6364c04884b76199ac256e9555654057",
}
MOVED_SHA = "3ffc6c9a92265c83042f1259f5758238b61cc4e2f0ee609c58d8b4dd136b8ced"
BED_WARNING = {
    "code": "1000C001",
    "level": 1,
    "message": "bed_temperature_too_high_than_filament",
    "params": ["0"],
}


def check_stages(stage: dict, applied: dict, source: dict, release: dict) -> None:
    if source["enable_prime_tower"] != "1" or applied != source | {
        "enable_prime_tower": "0"
    }:
        raise ValueError("unexpected Print::apply normalization")
    layers = [
        {"areaNm2": 80_000_000_000_000, "zNm": Decimal(z) * 1_000_000}
        for z in release["layerZ"]
    ]
    if stage != {
        "layers": layers,
        "moves": 818,
        "timelapseCode": 0,
        "warnings": [BED_WARNING],
    }:
        raise ValueError(f"unexpected source geometry or processor result: {stage}")


def settings(data: bytes) -> Counter:
    # Preserve repeated keys, including both representations of wipe_tower_x/y.
    _, rest = data.split(b"; CONFIG_BLOCK_START\n")
    block, _ = rest.split(b"; CONFIG_BLOCK_END")
    return Counter(block.decode().splitlines())


def check_settings(source: Counter, release: Counter) -> None:
    if source - release != Counter(
        [
            "; filament_multi_colors = #F2754E",
            "; nozzle_volume_type = standard",
            "; overhang_totally_speed = 10,10",
        ]
    ) or release - source != Counter(
        [
            "; compatible_machine_expression_group = ;;",
            "; compatible_printers_condition = ",
            '; compatible_process_expression_group = ""',
            "; different_settings_to_system = ;;",
            '; filament_multi_colors = ""',
            "; inherits_group = ;;",
            "; nozzle_volume_type = standard,standard,standard,standard",
            "; overhang_totally_speed = 10",
        ]
    ):
        raise ValueError("unexpected source/CLI G-code settings differences")


def compare(name: str, bundle: dict, cli: bytes) -> None:
    source = bundle[name + ".gcode"].encode()
    release = capture.output(cli)
    check_stages(
        json.loads(bundle[name + ".json"]),
        json.loads(bundle[name + ".applied.json"]),
        json.loads(bundle["source"]),
        release,
    )
    check_settings(settings(source), settings(cli))
    # The only changes are the eight settings above. Whole-file pins also
    # check ordering, duplicate entries and everything outside the blocks.
    expected = release | {
        "bytes": release["bytes"] - 198,
        "normalizedSha256": SOURCE_SHA[name],
        "effectiveSha256": "919c8fbb85a9efcc58240cbb07e27719fc994aa30d6b6ae5fafa03014ac4ab41",
    }
    actual = capture.output(source)
    if actual != expected:
        raise ValueError(f"{name} G-code differs: {factory.changed(actual, expected)}")
    print(
        f"U1 {name}: same executable {actual['executableSha256']}; "
        "8 config differences; source processor warning 1000C001, CLI plate warning empty",
        file=sys.stderr,
    )


def moved_plate(presets: dict, control: dict) -> bytes:
    export, log = capture.run("moved", presets)
    out = Path("/tmp/moved")
    plate = capture.completed_plate(out)
    if export != Path("/tmp/factory/export.json").read_bytes():
        raise ValueError("settings changed with placement")
    if plate["warning_message"] != control["plateWarning"] or log != {
        "log": control["diagnostics"],
        "dynamicRequests": control["sliceDynamicRequests"],
    }:
        raise ValueError("diagnostics changed with placement")
    data = (out / "plate_1.gcode").read_bytes()
    if capture.output(data)["normalizedSha256"] != MOVED_SHA:
        raise ValueError("unexpected translated CLI output")
    return data


if __name__ == "__main__":
    bundle = json.load(sys.stdin)
    control, presets = factory.replay(bundle)
    compare("original", bundle, Path("/tmp/factory/plate_1.gcode").read_bytes())
    compare("moved", bundle, moved_plate(presets, control))
    print(json.dumps(control, indent=2, sort_keys=True))
