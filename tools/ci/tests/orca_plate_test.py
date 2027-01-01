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
        for owner in catalog.OWNERS:
            (self.root / (owner + ".json")).write_text("{}")
        self.index = catalog.Catalog(self.root)
        self.base = self.write(catalog.LIBRARY, "base", sub_path="filament/base/source.json", flow="10")
        self.child = self.write(catalog.VENDOR, "child", inherits="base", instantiation="true")
        self.write(catalog.VENDOR, "extra")

    def write(self, owner, name, kind="filament", sub_path=None, **values):
        path = sub_path or f"{kind}/{name}.json"
        relative = f"{owner}/{path}"
        dest = self.root / relative
        dest.parent.mkdir(exist_ok=True, parents=True)
        dest.write_text(
            json.dumps({"type": kind, "name": name, "from": "system", **values}) + "\n"
        )
        self.index.indexes[owner].setdefault(kind + "_list", []).append(
            {"name": name, "sub_path": path}
        )
        return relative

    def test_library_ancestor_is_pinned_and_unselected_profiles_are_excluded(self):
        first, values = self.index.preset("filament", self.child)
        self.assertEqual(values["flow"], "10")
        file = self.root / self.base
        file.write_text(file.read_text().replace('"10"', '"11"'))
        second, values = self.index.preset("filament", self.child)
        self.assertEqual(values["flow"], "11")
        self.assertNotEqual(first["sha256"], second["sha256"])
        self.assertEqual(self.index.selected[Path(self.base)], file.read_bytes())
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
        _, values = self.index.preset("filament", self.child)
        self.assertEqual(values["flow"], "12")
        self.assertNotIn(Path(self.base), self.index.selected)

    def test_exact_leaf_path_wins_over_name_and_owner_conventions(self):
        library = self.write(
            catalog.LIBRARY, "child", sub_path="filament/nested/library.json",
            inherits="base", instantiation="true",
        )
        pin, values = self.index.preset("filament", library)
        self.assertEqual(pin["path"], library)
        self.assertEqual(pin["id"], "child")
        self.assertEqual(values["flow"], "10")
        self.assertNotIn(Path(self.child), self.index.selected)
        with self.assertRaises(ValueError):
            self.index.preset("filament", f"{catalog.LIBRARY}/filament/child.json")

    def test_reject_unbound_inputs(self):
        loop = self.write(catalog.VENDOR, "loop", inherits="loop")
        fragment = self.write(catalog.VENDOR, "fragment", include=["extra"], instantiation="true")
        orphan = self.write(catalog.VENDOR, "orphan", inherits="missing")
        duplicate = self.write(catalog.VENDOR, "duplicate")
        self.write(catalog.VENDOR, "duplicate", sub_path="filament/other.json")
        self.index.indexes[catalog.VENDOR]["filament_list"].append(
            {"name": "outside", "sub_path": "../outside.json"}
        )
        for path in (
            loop, fragment, orphan, duplicate,
            f"{catalog.VENDOR}/../outside.json", f"{catalog.VENDOR}/filament/extra.json",
            "/" + self.child, self.child.replace("/", "//"), self.child.replace("/", "\\"),
            self.child.replace("filament/", "./filament/"), "Unknown/filament/child.json",
        ):
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.index.preset("filament", path)
        with self.assertRaises(ValueError):
            self.index.preset("process", self.child)

    def generic_target(self, **compatibility):
        machine = self.write(
            catalog.CUSTOM, "Generic Printer", kind="machine", instantiation="true",
            printer_model="Generic Model", nozzle_diameter=["0.4"],
        )
        self.write(
            catalog.CUSTOM, "Generic Model", kind="machine_model",
            sub_path="machine/model.json",
        )
        self.write(
            catalog.CUSTOM, "process base", kind="process",
            compatible_printers=["Generic Printer"], compatible_printers_condition="",
        )
        process = self.write(
            catalog.CUSTOM, "Generic Process", kind="process", instantiation="true",
            inherits="process base", layer_height="0.2",
        )
        filament = self.write(
            catalog.LIBRARY, "Generic PLA @System", instantiation="true",
            hot_plate_temp=["55"], **compatibility,
        )
        return {"machine": machine, "process": process, "filaments": [filament], "bed": "High Temp Plate"}

    def test_empty_unconditional_list_stages_one_exact_library_slot(self):
        row = self.generic_target(compatible_printers=[])
        shadow = self.write(
            catalog.CUSTOM, "Generic PLA @Other Printer", instantiation="true",
            inherits="Generic PLA @System", compatible_printers=["Other Printer"],
        )
        target = self.index.target(row)
        self.assertEqual(target["tools"], 1)
        self.assertEqual(target["layerHeight"], 0.2)
        for kind in ("machine", "process"):
            self.assertEqual(target[kind]["path"], row[kind])
        (filament,) = target["filaments"]
        self.assertEqual(filament["path"], row["filaments"][0])
        self.assertEqual(self.index.selected[Path(filament["path"])], (self.root / filament["path"]).read_bytes())
        self.assertNotIn(Path(shadow), self.index.selected)

    def test_unsupported_compatibility_does_not_fall_back_to_unconditional(self):
        for values in (
            {},
            {"compatible_printers": ""},
            {"compatible_printers": [""]},
            {"compatible_printers": [], "compatible_printers_condition": "true"},
            {"compatible_printers": ["Generic Printer"], "compatible_printers_condition": "true"},
            {"compatible_printers": [], "compatible_prints_condition": "true"},
            {"compatible_printers": [], "compatible_prints": ["Another Process"]},
            {"compatible_printers": [], "excluded_from": ["Generic Printer"]},
        ):
            with self.subTest(values=values), self.assertRaises(ValueError):
                catalog.printer_list(values)

    def test_incompatible_printer_list_is_refused(self):
        row = self.generic_target(compatible_printers=["Other Printer"])
        with self.assertRaisesRegex(ValueError, "unsupported filament"):
            self.index.target(row)

    def test_process_expression_inherited_alongside_explicit_list_is_refused(self):
        row = self.generic_target(compatible_printers=[])
        base = self.root / catalog.CUSTOM / "process/process base.json"
        values = json.loads(base.read_bytes())
        base.write_bytes(catalog.encode({**values, "compatible_printers_condition": "true"}))
        with self.assertRaisesRegex(ValueError, "unsupported compatibility rule"):
            self.index.target(row)

    def test_library_exclusion_uses_inherited_list_even_if_shadow_is_not_selected(self):
        row = self.generic_target(compatible_printers=[])
        self.write(catalog.CUSTOM, "shadow base", compatible_printers=["Generic Printer"])
        self.write(
            catalog.CUSTOM, "Generic PLA @This Printer", instantiation="true",
            inherits="shadow base",
        )
        with self.assertRaisesRegex(ValueError, "library filament is excluded"):
            self.index.target(row)

    def test_unimplemented_alias_rule_is_refused(self):
        row = self.generic_target(compatible_printers=[])
        self.write(
            catalog.CUSTOM, "Some PLA", instantiation="true",
            alias="Generic PLA", compatible_printers=["Generic Printer"],
        )
        with self.assertRaisesRegex(ValueError, "cannot rule out a library filament exclusion"):
            self.index.target(row)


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
            "printer": "Generic Marlin Printer", "bed": "High Temp Plate", "nozzleMicrons": 400,
            "machine": preset("MyMarlin", "machine"), "process": preset("0.20", "process"),
            "filaments": [preset("PLA", "filament")],
        }
        self.catalog = {"targets": [None, None, None, self.target]}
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
            "printer_settings_id": "MyMarlin", "print_settings_id": "0.20", "filament_settings_id": ["PLA"],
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
        self.assertEqual(set(result["jobs"]), {"generic"})
        self.assertNotEqual(*result["jobs"]["generic"]["raw"])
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

    def test_smoke_records_real_warnings_instead_of_discarding_them(self):
        event = {"op": "warning", "code": "fixture", "message": "observed"}
        first, retry = self.capture["first"], self.capture["retry"]
        first["events"] = retry["events"] = [event]
        self.assertEqual(evidence.smoke(self.capture, self.catalog)["jobs"]["generic"]["warnings"], [event])
        retry["events"] = []
        with self.assertRaisesRegex(ValueError, "changed warnings on retry"):
            evidence.smoke(self.capture, self.catalog)

    def test_wrong_profile_chain_is_not_a_pass_even_with_the_same_display_name(self):
        first = self.capture["first"]
        first["result"]["recipe"]["selection"]["profiles"]["machine"]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "wrong machine profile chain"):
            evidence.smoke(self.capture, self.catalog)
