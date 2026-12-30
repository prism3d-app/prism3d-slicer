"""Closed controls for the adapter input projection, without upstream binaries."""

import json
import unittest
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory

catalog = import_module("engines.orca-adapter.catalog")
evidence = import_module("engines.orca-adapter.evidence")


class PlateProfiles(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        for vendor in (catalog.VENDOR, catalog.LIBRARY):
            (self.root / (vendor + ".json")).write_text('{"filament_list":[]}')
        self.index = catalog.Catalog(self.root)
        self.write(catalog.LIBRARY, "base", flow="10")
        self.write(catalog.VENDOR, "child", inherits="base", instantiation="true")
        self.write(catalog.VENDOR, "extra")

    def write(self, vendor, name, **values):
        path = Path("filament") / (name + ".json")
        dest = self.root / vendor / path
        dest.parent.mkdir(exist_ok=True, parents=True)
        dest.write_text(
            json.dumps({"type": "filament", "name": name, "from": "system", **values})
        )
        self.index.indexes[vendor]["filament_list"].append(
            {"name": name, "sub_path": str(path)}
        )
        return dest

    def test_library_ancestor_is_pinned_and_unselected_profiles_are_excluded(self):
        first, values = self.index.preset("filament", "child")
        self.assertEqual(values["flow"], "10")
        file = self.root / catalog.LIBRARY / "filament/base.json"
        file.write_text(file.read_text().replace('"10"', '"11"'))
        second, values = self.index.preset("filament", "child")
        self.assertEqual(values["flow"], "11")
        self.assertNotEqual(first["sha256"], second["sha256"])
        self.index.manifests()
        self.assertEqual(
            [
                row["name"]
                for row in self.index.indexes[catalog.VENDOR]["filament_list"]
            ],
            ["child"],
        )

    def test_vendor_parent_precedes_same_named_library_file(self):
        self.write(catalog.VENDOR, "base", flow="12")
        _, values = self.index.preset("filament", "child")
        self.assertEqual(values["flow"], "12")
        self.assertNotIn(
            Path(catalog.LIBRARY) / "filament/base.json", self.index.selected
        )

    def test_reject_unbound_inputs(self):
        self.write(catalog.VENDOR, "loop", inherits="loop")
        self.write(catalog.VENDOR, "fragment", include=["extra"], instantiation="true")
        self.write(catalog.VENDOR, "orphan", inherits="missing")
        self.write(catalog.VENDOR, "duplicate")
        self.write(catalog.VENDOR, "duplicate")
        self.index.indexes[catalog.VENDOR]["filament_list"].append(
            {"name": "outside", "sub_path": "../outside.json"}
        )
        for name in ("loop", "fragment", "orphan", "duplicate", "outside", "extra"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.index.preset("filament", name)


class Evidence(unittest.TestCase):
    def test_refuse_partial_or_wrong_run(self):
        with self.assertRaisesRegex(ValueError, "incomplete exercise"):
            evidence.summarize({"results": {}, "repeat": {}}, {})
        with self.assertRaisesRegex(ValueError, "wrong SDK artifact"):
            evidence.check_job({"result": {"output": {}}, "gcode": "G1 X1"}, {}, {})
