"""Closed controls for the adapter input projection, without upstream binaries."""

import json
import unittest
from copy import deepcopy
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

catalog = import_module("engines.orca-adapter.catalog")
evidence = import_module("engines.orca-adapter.evidence")
capacity = import_module("engines.orca-adapter.capacity")
sha = evidence.gate.sha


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
    def test_reject_capture_from_a_different_client_before_interpreting_jobs(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        client = root / "consumer.js"
        client.write_bytes(b"packed client")
        with patch.object(evidence, "CLIENT", client):
            with self.assertRaisesRegex(ValueError, "wrong packed SDK consumer"):
                evidence.verify_build({"clientSha256": sha(b"in-tree client")}, {}, root)

    def test_short_budgets_must_reach_the_same_final_block(self):
        control = {"firstPass": 11, "output": {"bytes": 15}, "scratch": 35}
        progress = {"firstPassBytes": 11, "postBytes": 12, "scratchBytes": 32}
        edges = {
            "scratch": {**progress, "refusedGrowth": 3, "refusedOutput": 0},
            "output": {**progress, "refusedGrowth": 0, "refusedOutput": 15},
        }
        self.assertEqual(capacity.check_boundaries(edges, control), edges)
        for field in (*progress, "refusedGrowth", "refusedOutput"):
            for channel in edges:
                with (
                    self.subTest(field=field, channel=channel),
                    self.assertRaises(ValueError),
                ):
                    drift = deepcopy(edges)
                    drift[channel][field] += 1
                    capacity.check_boundaries(drift, control)

    def test_keep_each_checked_downloads_own_time_and_memory(self):
        first = {
            "timing": {"firstProgressMs": 12.5, "downloadMs": 90},
            "evidence": {"scratchBytes": 61, "capacity": 256},
            "result": {"output": {"bytes": 42}},
        }
        repeat = {
            **first,
            "timing": {"firstProgressMs": 7, "downloadMs": 58.75},
            "evidence": {"scratchBytes": 54, "capacity": 128},
        }
        self.assertEqual(evidence.resources(first), {
            "firstProgressMs": 12.5, "downloadMs": 90, "scratchBytes": 61, "capacity": 256,
        })
        self.assertEqual(evidence.resources(repeat), {
            "firstProgressMs": 7, "downloadMs": 58.75, "scratchBytes": 54, "capacity": 128,
        })
        for values in (
            {}, {"downloadMs": 1}, {"firstProgressMs": -1, "downloadMs": 1},
            {"firstProgressMs": 2, "downloadMs": 1},
            {"firstProgressMs": 0, "downloadMs": 0},
            {"firstProgressMs": True, "downloadMs": 1},
            {"firstProgressMs": 0, "downloadMs": float("inf")},
            {"firstProgressMs": float("nan"), "downloadMs": 1},
        ):
            with self.subTest(timing=values), self.assertRaisesRegex(ValueError, "timing"):
                evidence.resources({**first, "timing": values})
        for change in ({"scratchBytes": 41}, {"capacity": 0}, {"capacity": 512 * 1024**2 + 1}):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "memory"):
                evidence.resources({**first, "evidence": {**first["evidence"], **change}})

    def test_refuse_partial_or_wrong_run(self):
        with self.assertRaisesRegex(ValueError, "incomplete exercise"):
            evidence.summarize({"results": {}, "repeat": {}}, {})
        with self.assertRaisesRegex(ValueError, "wrong SDK artifact"):
            evidence.check_job({"result": {"output": {}}, "gcode": "G1 X1"}, {}, {})

    def test_diagnostics_still_block_release_and_historical_drift(self):
        outputs = {name: {"normalized": digest} for name, digest in evidence.HISTORICAL.items()}
        result = {"jobs": outputs, "capacity": {"wide": outputs["wide"]}, "releaseDifferences": []}
        evidence.check_historical_drift(result)
        with patch.dict(result, {"releaseDifferences": ["original"]}):
            with self.assertRaisesRegex(ValueError, "release=.*original"):
                evidence.check_historical_drift(result)
        outputs["fine"]["normalized"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "historical=.*fine"):
            evidence.check_historical_drift(result)


class SmokeEvidence(unittest.TestCase):
    def setUp(self):
        def preset(name, kind):
            return {"id": name, "sha256": sha(name.encode()), "path": f"Snapmaker/{kind}/{name}.json"}

        self.target = {
            "printer": "Snapmaker A250", "bed": "High Temp Plate", "nozzleMicrons": 400,
            "machine": preset("A250", "machine"), "process": preset("0.20", "process"),
            "filaments": [preset("PLA", "filament")],
        }
        self.catalog = {"targets": [None, None, self.target]}
        pins = {"wasm": "1" * 64, "worker": "2" * 64, "catalog": "3" * 64}
        recipe = {"selection": {
            "distribution": {"commit": evidence.provenance.UPSTREAM},
            "target": {"printer": self.target["printer"], "nozzleMicrons": 400},
            "build": {"artifactSha256": pins["wasm"], "adapterSha256": pins["worker"]},
            "profiles": {
                "catalogSha256": pins["catalog"],
                **{key: evidence.preset_identity(self.target[key]) for key in ("machine", "process")},
                "filaments": [evidence.preset_identity(self.target["filaments"][0])],
            },
        }}
        settings = json.dumps({
            "printer_model": self.target["printer"], "curr_bed_type": self.target["bed"],
            "printer_settings_id": "A250", "print_settings_id": "0.20", "filament_settings_id": ["PLA"],
        })
        gcode = (
            "; HEADER_BLOCK_START\n; generated by OrcaSlicer 2.5.5 on 2026-12-31 at 20:00:01\n"
            "G1 X1 E1\n; EXECUTABLE_BLOCK_END\n"
            "; CONFIG_BLOCK_START\n; curr_bed_type = High Temp Plate\n; CONFIG_BLOCK_END\n"
            "; total layers count = 1\n"
        )
        size = len(gcode)
        first = {
            "placed": [evidence.BOX], "budget": capacity.STANDARD.copy(), "events": [],
            "gcode": gcode, "estimates": {"seconds": 1, "grams": 1},
            "timing": {"firstProgressMs": 10, "downloadMs": 20},
            "result": {"output": {"sha256": sha(gcode.encode()), "bytes": size}, "recipe": recipe},
            "evidence": {"settings": settings, "postBytes": size, "scratchBytes": size * 2, "capacity": 512},
        }
        retry = deepcopy(first)
        retry["budget"]["outputBytes"] = size
        self.change_output(retry, gcode.replace("20:00:01", "20:00:03"))
        refused = {
            "loaded": True, "failure": "limit", "budget": {**capacity.STANDARD, "outputBytes": size - 1},
            "evidence": {"refusedOutput": size, "refusedGrowth": 0},
        }
        self.capture = {"closed": 3, "pins": pins, "first": first, "retry": retry, "refused": refused}

    @staticmethod
    def change_output(row, gcode):
        artifact = gcode.encode()
        row["gcode"] = gcode
        row["evidence"]["postBytes"] = len(artifact)
        row["result"]["output"] = {"sha256": sha(artifact), "bytes": len(artifact)}

    def test_smoke_uses_current_retry_not_a_historical_export(self):
        with patch.dict(evidence.HISTORICAL, {"second": "0" * 64}):
            result = evidence.smoke(self.capture, self.catalog)
        self.assertEqual(result["status"], "smoke-pass")
        self.assertEqual(set(result["jobs"]), {"second"})
        self.assertNotEqual(*result["jobs"]["second"]["raw"])
        self.assertNotIn("capacity", result)

    def test_sealed_download_and_refusal(self):
        first = self.capture["first"]
        for field, value, reason in (
            ("placed", ["elsewhere"], "wrong smoke plate"),
            ("budget", {**capacity.STANDARD, "outputBytes": 1}, "wrong smoke download budget"),
            ("failure", "native", "smoke download failed"),
        ):
            with self.subTest(field=field), patch.dict(first, {field: value}):
                with self.assertRaisesRegex(ValueError, reason):
                    evidence.smoke(self.capture, self.catalog)
        refusal = self.capture["refused"]
        for change, reason in (
            ({"loaded": False}, "missing real output refusal"),
            ({"gcode": "G1 X1"}, "partial smoke download"),
            ({"evidence": {"refusedOutput": 0, "refusedGrowth": 1}}, "wrong refusal channel"),
        ):
            with self.subTest(change=change), patch.dict(refusal, change):
                with self.assertRaisesRegex(ValueError, reason):
                    evidence.smoke(self.capture, self.catalog)
        self.change_output(first, first["gcode"].split("; total layers count")[0])
        with self.assertRaisesRegex(ValueError, "missing smoke export footer"):
            evidence.smoke(self.capture, self.catalog)

    def test_retry_must_reproduce_output_and_close_the_worker(self):
        with patch.dict(self.capture, {"closed": 2}), self.assertRaisesRegex(ValueError, "worker lifecycle"):
            evidence.smoke(self.capture, self.catalog)
        retry = self.capture["retry"]
        self.change_output(retry, retry["gcode"].replace("G1 X1 E1", "G1 X2 E1"))
        with self.assertRaisesRegex(ValueError, "changed smoke output on retry"):
            evidence.smoke(self.capture, self.catalog)

    def test_wrong_profile_chain_is_not_a_pass_even_with_the_same_display_name(self):
        first = self.capture["first"]
        first["result"]["recipe"]["selection"]["profiles"]["machine"]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "wrong machine profile chain"):
            evidence.smoke(self.capture, self.catalog)
