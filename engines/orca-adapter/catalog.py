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
TEMP = {
    "Textured PEI Plate": "textured_plate_temp",
    "High Temp Plate": "hot_plate_temp",
}


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Catalog:
    def __init__(self, source):
        self.source = source
        self.indexes = {
            v: json.loads((source / f"{v}.json").read_bytes())
            for v in (VENDOR, LIBRARY)
        }
        self.selected = {}

    def locate(self, kind, name, vendor):
        for owner in dict.fromkeys((vendor, LIBRARY)):
            entries = self.indexes[owner][kind + "_list"]
            matches = [r["sub_path"] for r in entries if r["name"] == name]
            if matches:
                (path,) = matches
                if Path(path).is_absolute() or ".." in Path(path).parts:
                    raise ValueError("invalid resource path")
                return owner, Path(owner) / path
        raise ValueError(f"missing {kind} preset: {name}")

    def chain(self, kind, name):
        result = []
        vendor = VENDOR
        seen = set()
        while name:
            vendor, path = self.locate(kind, name, vendor)
            if path in seen:
                raise ValueError("cyclic inheritance")
            seen.add(path)
            data = (self.source / path).read_bytes()
            raw = json.loads(data)
            if raw["name"] != name or raw["type"] != kind or raw.get("include"):
                raise ValueError("unexpected profile identity or includes")
            self.selected[path] = data
            result.append((path, raw))
            name = raw.get("inherits")
        return list(reversed(result))

    def preset(self, kind, name):
        chain = self.chain(kind, name)
        path, leaf = chain[-1]
        if leaf.get("instantiation") != "true" or leaf["from"] != "system":
            raise ValueError("not an instantiated system preset")
        pins = [(str(p), digest(self.selected[p])) for p, _ in chain]
        pin = {"id": name, "sha256": digest(encode(pins)), "path": str(path)}
        # Validation of this small projection only; never feed this overlay to Orca.
        return pin, {k: v for _, row in chain for k, v in row.items()}

    def target(self, row):
        machine, printer = self.preset("machine", row["machine"])
        process, params = self.preset("process", row["process"])
        model = printer["printer_model"]
        self.chain("machine_model", model)
        diameters = printer["nozzle_diameter"]
        if (
            set(diameters) != {"0.4"}
            or machine["id"] not in params["compatible_printers"]
        ):
            raise ValueError("unsupported machine or process")
        filaments = []
        for name in row["filaments"]:
            pin, material = self.preset("filament", name)
            if (
                machine["id"] not in material["compatible_printers"]
                or int(material[TEMP[row["bed"]]][0]) <= 0
            ):
                raise ValueError("unsupported filament or bed")
            filaments.append(pin)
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
        for vendor, manifest in self.indexes.items():
            for key, rows in manifest.items():
                if key.endswith("_list"):
                    manifest[key] = [
                        r for r in rows if Path(vendor) / r["sub_path"] in self.selected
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
    files = {str(p): digest(b) for p, b in catalog.selected.items()}
    metadata = {
        "version": catalog.indexes[VENDOR]["version"],
        "inputs": files,
        "targets": targets,
    }
    (output / "catalog.json").write_bytes(encode(metadata))


if __name__ == "__main__":
    stage(Path(sys.argv[1]), Path(sys.argv[2]))
