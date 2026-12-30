"""Check local factory exports against the two offline release replays."""

import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

# Release --export-settings before per-plate processing. Order in vectors matters.
EXPORTS = {
    "comparison": {
        "source": "8fb5d71afc04ce442cad14e9c1a4848bfafaa424a30ee99838a1549606bcdf0c",
        "single": "046007af4d60f1e543338122d732df7332e8cb9108a5159b8b6019f183712b7d",
        "pair": "d4ef9daf095b40eb13971d37e7aabeaeed79b04c9db67bf3c024939fb1458fd2",
        "retarget": "5255b137b140af890b0e733dd2bffe71d6081c8497cb53139f8303c1482f69f0",
    },
    "factory": {
        "source": "3b7184faf1c67fb34c56c13330bd8afd5a58d8a553ebf90c343f486e1f0f9c77",
        "single": "861f78fe27dbd81f9bb99cc4997cdc923e13a9b29911d0ee73c5013dd7bbde81",
        "pair": "400e0a5df9b0fda6feff1c0b07e6072d14d24cafd711abbfcb0e43292dbebafb",
        "retarget": "8d9170ce8c55cbcc808953877331bc096cf1e94b450db74ea3ed1ab84917d174",
    },
}


def encoded(value):
    return json.dumps(value, sort_keys=True).encode()


def differences(native, export):
    return {
        "onlySource": sorted(native.keys() - export.keys()),
        "onlyRelease": sorted(export.keys() - native.keys()),
        "changed": sorted(
            k for k in native.keys() & export.keys() if native[k] != export[k]
        ),
    }


def check_project(native, export, project):
    # These must match even where other native and CLI options diverge.
    for key in (
        "printer_settings_id",
        "print_settings_id",
        "filament_settings_id",
        "filament_ids",
        "filament_self_index",
        "filament_colour",
        "flush_volumes_matrix",
        "extruder_nozzle_count",
        "extruder_nozzle_volume_type",
    ):
        if native[key] != export[key]:
            raise ValueError(f"Factory mismatch: {key}")
    expected = export.copy()
    if native["printer_model"] == "Bambu Lab H3C":
        # CLI dense indices, no physical AMS, and split_nozzle_stats_for_export.
        expected.update(
            ams_nozzle_idx=["-1"],
            extruder_nozzle_diameter=native["extruder_nozzle_diameter"],
            extruder_nozzle_stats=["Standard#9"],
            extruder_nozzle_stats_new=native["extruder_nozzle_stats_new"],
        )
    if project != expected:
        raise ValueError(f"Unexpected 3MF settings: {differences(expected, project)}")


def check_export(mode):
    name = {"source": "P1S", "pair": "pair"}.get(mode, "H3C")
    native = json.loads(Path("/factory.json").read_bytes())[name]
    root = Path("/in")
    catalog = hashlib.sha256((root / "catalog.sha256").read_bytes()).hexdigest()
    metadata = json.loads((root / "profiles.json").read_bytes())
    variant = "factory" if metadata["catalogSha256"] == catalog else "comparison"
    export = json.loads(Path("export.json").read_bytes())
    pin = hashlib.sha256(encoded(export)).hexdigest()
    if pin != EXPORTS[variant][mode]:
        raise ValueError(f"Unreviewed {variant} {mode} export: {pin}")
    with ZipFile("plate.3mf") as archive:
        project = json.loads(archive.read("Metadata/project_settings.config"))
    check_project(native, export, project)
    return {
        "variant": variant,
        "export": pin,
        "project": hashlib.sha256(encoded(project)).hexdigest(),
        "union": len(native.keys() | export.keys()),
        **differences(native, export),
    }


def cli_leaf(native, target, key, expected_name, version):
    preset = native[f"{target}_{key}"]
    if (
        preset["name"] != expected_name
        or preset["version"] != version
        or preset["from"] != "system"
    ):
        raise ValueError("Wrong factory leaf")
    if key in ("machine", "process"):
        return {**preset, "type": key}
    # The serializer stores the inherited ID on the project, not the leaf.
    project = native["pair" if key == "matte" else target]
    materials = zip(
        project["filament_settings_id"], project["filament_ids"], strict=True
    )
    (filament_id,) = [fid for name, fid in materials if name == expected_name]
    return {**preset, "type": "filament", "filament_id": filament_id}


def stage():
    from presets import MODELS, VERSION, digest, validate_options

    root = Path("/in")
    native = json.loads(Path("/factory.json").read_bytes())
    metadata = json.loads((root / "profiles.json").read_bytes())
    metadata["catalogSha256"] = digest((root / "catalog.sha256").read_bytes())
    for target in MODELS:
        pins = metadata["targets"][target]
        for key, pin in pins.items():
            preset = cli_leaf(native, target, key, pin["id"], VERSION)
            validate_options(preset, pins["machine"]["id"])
            data = encoded(preset)
            (root / target / f"{key}.json").write_bytes(data)
            pin["sha256"] = digest(data)
    (root / "profiles.json").write_bytes(encoded(metadata))


if __name__ == "__main__":
    stage()
