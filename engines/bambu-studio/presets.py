"""Resolve only the pinned BBL test profiles. No user files, paths or scripts."""

import hashlib
import json
import sys
from pathlib import Path

MODELS = {"P1S": "C12", "H3C": "N10"}
VERSION = "02.09.02.65"
COMMIT = "7aff212e8ab491fb29065973e65de5e5fe0918b8"
ELF = "d9d073091031c82201561d8a1cae0d834817239fc31f2cf36131b12e2495d02f"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def validate_leaf(preset, machine_name):
    if preset["instantiation"] != "true" or preset["from"] != "system":
        raise ValueError("Not a system leaf")
    validate_options(preset, machine_name)


def validate_options(preset, machine_name):
    if (
        preset["type"] != "machine"
        and machine_name not in preset["compatible_printers"]
    ):
        raise ValueError("Incompatible machine")
    if any(
        preset.get(k) for k in ("post_process", "plugins", "slicing_pipeline_plugin")
    ):
        raise ValueError("Unsupported host hook")


class Catalog:
    def __init__(self, root):
        self.root = root
        self.inputs = {}
        self.catalog = json.loads(self.read("profiles/BBL.json"))

    def read(self, path):
        if Path(path).is_absolute() or ".." in Path(path).parts:
            raise ValueError("Non-local preset")
        data = (self.root / path).read_bytes()
        self.inputs[path] = digest(data)
        return data

    def resolve(self, kind, name, stack=()):
        if name in stack:
            raise ValueError("Cyclic BBL profile")
        (item,) = [p for p in self.catalog[kind + "_list"] if p["name"] == name]
        raw = json.loads(self.read("profiles/BBL/" + item["sub_path"]))
        # The separate machine template fragments omit their type.
        if raw["name"] != name or raw.get("type", kind) != kind:
            raise ValueError("Wrong BBL preset")
        parent = raw.pop("inherits", None)
        includes = raw.pop("include", [])
        path = (*stack, name)
        resolved = self.resolve(kind, parent, path) if parent else {}
        for fragment in includes:
            resolved.update(self.resolve(kind, fragment, path))
        resolved.update(raw)
        return resolved

    def profiles(self, target):
        name = f"Bambu Lab {target}"
        model = self.resolve("machine_model", name)
        machine = self.resolve("machine", name + " 0.4 nozzle")
        if model["model_id"] != MODELS[target] or machine["printer_model"] != name:
            raise ValueError("Wrong machine")
        if machine["nozzle_diameter"] != ["0.4"]:
            raise ValueError("Unsupported nozzle")
        (pla,) = machine["default_filament_profile"]
        result = {
            "machine": machine,
            "process": self.resolve("process", machine["default_print_profile"]),
            "basic": self.resolve("filament", pla),
        }
        if target == "H3C":
            result["matte"] = self.resolve("filament", "Bambu PLA Matte @BBL H3C")
        for preset in result.values():
            validate_leaf(preset, machine["name"])
        return result


def prepare(root, output):
    index = Catalog(root)
    for name in (
        "profiles/BBL/cli_config.json",
        *sorted(
            str(p.relative_to(root))
            for folder in ("flush", "info")
            for p in (root / folder).iterdir()
            if p.is_file()
        ),
    ):
        index.read(name)
    targets = {}
    for target in MODELS:
        dest = output / target
        dest.mkdir()
        targets[target] = {}
        for key, preset in index.profiles(target).items():
            data = json.dumps(preset, sort_keys=True).encode()
            (dest / f"{key}.json").write_bytes(data)
            targets[target][key] = {"id": preset["name"], "sha256": digest(data)}
    manifest = "".join(f"{pin}  {path}\n" for path, pin in sorted(index.inputs.items()))
    (output / "selected.sha256").write_text(manifest)
    metadata = {
        "commit": COMMIT,
        "release": VERSION,
        "artifact": ELF,
        "catalog": index.catalog["version"],
        "catalogSha256": digest(manifest.encode()),
        "targets": targets,
    }
    (output / "profiles.json").write_text(json.dumps(metadata, sort_keys=True))


if __name__ == "__main__":
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))
