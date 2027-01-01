"""Stage selected system chains from the checksum-verified Orca archive.

This produces IDs and input pins, not flattened settings. Orca resolves
the embedded manifests and their original paths when configuring a plate.
"""

import hashlib
import json
import sys
from pathlib import Path

VENDOR = "Snapmaker"
LIBRARY = "OrcaFilamentLibrary"
CUSTOM = "Custom"
OWNERS = (VENDOR, CUSTOM, LIBRARY)
TEMP = {
    "Textured PEI Plate": "textured_plate_temp",
    "High Temp Plate": "hot_plate_temp",
}


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def resource_path(value):
    path = Path(value)
    if (
        not path.parts or path.is_absolute() or ".." in path.parts
        or "\\" in value or path.as_posix() != value
    ):
        raise ValueError("invalid resource path")
    return path


def printer_list(values):
    # Orca's unconditional list rule only. Do not treat a missing list, an
    # expression, or other constraints as permission to select a preset.
    if (
        values.get("compatible_printers_condition", "") != ""
        or values.get("compatible_prints_condition", "") != ""
        or values.get("compatible_prints", []) != []
        or values.get("excluded_from", []) != []
    ):
        raise ValueError("unsupported compatibility rule")
    names = values.get("compatible_printers")
    if not isinstance(names, list) or any(not isinstance(n, str) or not n for n in names):
        raise ValueError("expected an explicit compatible_printers list")
    return names


def projection(chain):
    # Validation only; never feed this overlay to Orca.
    return {k: v for _, row, _ in chain for k, v in row.items()}


class Catalog:
    def __init__(self, source):
        self.source = source
        self.indexes = {
            v: json.loads((source / f"{v}.json").read_bytes())
            for v in OWNERS
        }
        self.selected = {}

    def entries(self, owner, kind):
        return self.indexes[owner].get(kind + "_list", [])

    def named_path(self, kind, name, owners):
        for owner in owners:
            matches = [r["sub_path"] for r in self.entries(owner, kind) if r["name"] == name]
            if matches:
                (path,) = matches
                return Path(owner) / resource_path(path)
        raise ValueError(f"missing {kind} preset: {name}")

    def read_preset(self, kind, path, name):
        data = (self.source / path).read_bytes()
        raw = json.loads(data)
        if raw["name"] != name or raw["type"] != kind:
            raise ValueError("unexpected profile identity")
        return raw, data

    def locate(self, kind, path):
        owner, *parts = path.parts
        if owner not in self.indexes or not parts:
            raise ValueError("invalid preset owner or path")
        sub_path = Path(*parts).as_posix()
        entries = self.entries(owner, kind)
        matches = [r["name"] for r in entries if r["sub_path"] == sub_path]
        if len(matches) != 1:
            raise ValueError(f"path not uniquely listed as a {kind} preset: {path}")
        (name,) = matches
        if sum(r["name"] == name for r in entries) != 1:
            raise ValueError(f"ambiguous {kind} preset: {name}")
        return owner, name

    def chain(self, kind, path):
        path = resource_path(path)
        result = []
        seen = set()
        while True:
            if path in seen:
                raise ValueError("cyclic inheritance")
            seen.add(path)
            owner, name = self.locate(kind, path)
            raw, data = self.read_preset(kind, path, name)
            if raw.get("include"):
                raise ValueError("unsupported profile includes")
            result.append((path, raw, data))
            parent = raw.get("inherits")
            if not parent:
                return list(reversed(result))
            owners = (owner, LIBRARY) if kind == "filament" and owner != LIBRARY else (owner,)
            path = self.named_path(kind, parent, owners)

    def select(self, chain):
        self.selected.update((path, data) for path, _, data in chain)

    def preset(self, kind, path):
        chain = self.chain(kind, path)
        path, leaf, _ = chain[-1]
        if leaf.get("instantiation") != "true" or leaf.get("from") != "system":
            raise ValueError("not an instantiated system preset")
        self.select(chain)
        pins = [(p.as_posix(), digest(data)) for p, _, data in chain]
        pin = {"id": leaf["name"], "sha256": digest(encode(pins)), "path": path.as_posix()}
        return pin, projection(chain)

    def check_library_exclusions(self, filament, printer_owner, printer_names):
        # Orca shadows a generic library alias with printer-specific filaments.
        # As in PresetBundle::check_duplicate_filament_subtypes, printer-specific
        # lists are same-vendor. Check the original manifests, not the staged subset.
        # Only the ordinary name-derived alias rule is supported here.
        alias = filament.partition("@")[0].rstrip()
        for owner in dict.fromkeys((printer_owner, LIBRARY)):
            for entry in self.entries(owner, "filament"):
                name = entry["name"]
                path = Path(owner) / resource_path(entry["sub_path"])
                raw, _ = self.read_preset("filament", path, name)
                if raw.get("alias") or raw.get("include"):
                    raise ValueError("cannot rule out a library filament exclusion")
                if raw.get("instantiation") != "true" or name.partition("@")[0].rstrip() != alias:
                    continue
                values = projection(self.chain("filament", path.as_posix()))
                if printer_names.intersection(printer_list(values)):
                    raise ValueError("library filament is excluded for this printer")

    def filament(self, path, bed, machine_name, printer_owner, parent_name):
        pin, material = self.preset("filament", path)
        compatible = printer_list(material)
        if (compatible and machine_name not in compatible) or int(material[TEMP[bed]][0]) <= 0:
            raise ValueError("unsupported filament or bed")
        if not compatible and Path(path).parts[0] == LIBRARY:
            self.check_library_exclusions(pin["id"], printer_owner, {machine_name, parent_name})
        return pin

    def target(self, row):
        machine, printer = self.preset("machine", row["machine"])
        process, params = self.preset("process", row["process"])
        model = printer["printer_model"]
        owner = Path(machine["path"]).parts[0]
        model_path = self.named_path("machine_model", model, (owner,))
        self.select(self.chain("machine_model", model_path.as_posix()))
        diameters = printer["nozzle_diameter"]
        compatible = printer_list(params)
        if set(diameters) != {"0.4"} or (compatible and machine["id"] not in compatible):
            raise ValueError("unsupported machine or process")
        filaments = [
            self.filament(path, row["bed"], machine["id"], owner, printer.get("inherits", ""))
            for path in row["filaments"]
        ]
        if not 1 <= len(filaments) <= min(len(diameters), 2):
            raise ValueError("invalid slot count")
        return {
            "machine": machine,
            "process": process,
            "filaments": filaments,
            "printer": model,
            "tools": len(diameters),
            "nozzleMicrons": 400,
            "bed": row["bed"],
            "layerHeight": float(params["layer_height"]),
        }

    def manifests(self):
        paths = {path.as_posix() for path in self.selected}
        for vendor, manifest in self.indexes.items():
            for key, rows in manifest.items():
                if key.endswith("_list"):
                    manifest[key] = [
                        r for r in rows if f'{vendor}/{r["sub_path"]}' in paths
                    ]
            self.selected[Path(vendor + ".json")] = encode(manifest)


def stage(source, output):
    catalog = Catalog(source)
    targets = [
        catalog.target(row)
        for row in json.loads(Path(__file__).with_name("targets.json").read_bytes())
    ]
    catalog.manifests()
    for path, data in catalog.selected.items():
        dest = output / "profiles" / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    files = {p.as_posix(): digest(b) for p, b in catalog.selected.items()}
    metadata = {
        "version": catalog.indexes[VENDOR]["version"],
        "inputs": files,
        "targets": targets,
    }
    (output / "catalog.json").write_bytes(encode(metadata))


if __name__ == "__main__":
    stage(Path(sys.argv[1]), Path(sys.argv[2]))
