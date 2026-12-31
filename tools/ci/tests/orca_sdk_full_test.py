"""Exercise the app-free comparison with synthetic captures, no native launches."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from importlib import import_module
from itertools import product
from pathlib import Path
from unittest.mock import patch

from tools.ci import native_engines

full = import_module("engines.orca-adapter.sdk_full")
reference = full.reference


def attempt(size, scratch, meshes, settings):
    return {
        "result": {"output": {"bytes": size}},
        "events": [{"op": "warning", "code": "orca.1000C001"}],
        "evidence": {"settings": settings, "scratchBytes": scratch},
        "estimates": {"seconds": 900}, "placed": meshes, "budget": full.EXPANDED.copy(),
    }


def retries(row):
    repeat = deepcopy(row)
    repeat["budget"].update(outputBytes=row["result"]["output"]["bytes"],
                            scratchBytes=row["evidence"]["scratchBytes"])
    return {"first": row, "repeat": repeat}


class FullReplay(unittest.TestCase):
    def setUp(self):
        self.stage = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.controls = reference.controls()
        self.observations = {}
        for name, (meshes, settings, size, digest) in self.controls.items():
            self.observations[name] = {
                "meshes": list(meshes.values()), "settings": settings, "settingsVerified": True,
                "bytes": size, "normalized": digest, "warnings": ["1000C001"],
            }
        self.enterContext(patch.object(reference, "observe_plate", side_effect=self.native_plate))

    def native_plate(self, root, name, meshes, settings):
        self.assertEqual((meshes, settings), self.controls[name][:2])
        row = self.observations[name].copy()
        if self.arch == "amd64" and root.parent.name == "reference":
            row["bytes"], row["normalized"] = full.contraction_results.AMD64[name]
        return row

    def drivers(self, arch):
        self.arch = arch
        drivers = {}
        for label, source in (("reference", reference), ("portable", full.portable)):
            root = self.stage / label / "result"
            root.mkdir(parents=True, exist_ok=True)
            (root / "identity.sha256").write_bytes(source.LOCKS[arch].read_bytes())
            drivers[label] = full.compare_driver(root, arch, label)
        return drivers

    def test_negative_controls_are_not_an_alternate_sdk_or_portable_output(self):
        changes = (("normalized", "a" * 64), ("settings", "b" * 64),
                   ("bytes", 1), ("warnings", []), ("matchesSdk", None))
        for arch in ("arm64", "amd64"):
            drivers = self.drivers(arch)
            for label, name in product(drivers, self.controls):
                driver = drivers[label]
                full.check_driver(driver, arch, label)
                self.assertEqual(driver[name]["matchesSdk"], label == "portable" or arch == "arm64")
                for key, value in changes:
                    changed = deepcopy(driver)
                    changed[name][key] = value
                    with self.subTest(arch=arch, label=label, plate=name, key=key), self.assertRaises(ValueError):
                        full.check_driver(changed, arch, label)
            with self.assertRaisesRegex(ValueError, "executable"):
                full.check_driver(drivers["portable"], arch, "reference")
            with self.assertRaisesRegex(ValueError, "identities"):
                full.compare_driver(self.stage / "reference/result", arch, "portable")

    def test_sdk_binds_both_attempts_and_exact_retry_budgets(self):
        controls = {}
        plate = {}
        for name, (meshes, _, size, digest) in self.controls.items():
            controls[name] = meshes, full.gate.sha(name.encode()), size, digest
            plate[name] = attempt(size, size * 2, list(meshes.values()), name)
        capture = {
            "results": {"pair": plate["pair"]}, "repeat": {"pair": deepcopy(plate["pair"])},
            "large": retries(plate["nine"]), "expanded": retries(attempt(800_000, 1_700_000, [], "wide")),
        }
        jobs = {"pair": self.observations["pair"]}
        self.enterContext(patch.object(reference, "controls", return_value=controls))
        full.check_downloads(capture, jobs, self.observations)
        for path, value in (
            ("results.pair.placed", []), ("repeat.pair.evidence.settings", "nine"),
            ("large.first.events", []), ("large.repeat.result.output.bytes", 1),
            ("large.repeat.budget.scratchBytes", 1), ("large.first.budget.timeoutMs", 1),
            ("expanded.repeat.budget.outputBytes", 1), ("expanded.repeat.estimates", {}),
        ):
            changed = deepcopy(capture)
            *keys, field = path.split(".")
            target = changed
            for key in keys:
                target = target[key]
            target[field] = value
            with self.subTest(path=path), self.assertRaises(ValueError):
                full.check_downloads(changed, jobs, self.observations)
        for name, (_, digest) in full.contraction_results.AMD64.items():
            with patch.dict(self.observations[name], normalized=digest), self.assertRaisesRegex(ValueError, "digest"):
                full.check_downloads(capture, jobs, self.observations)

    def test_short_or_wrong_host_captures_cannot_complete_full_replay(self):
        for platform, closed in (("linux/amd64", 33), ("linux/arm64", 36), ("linux/amd64", 36)):
            data = {"platform": platform, "closed": closed, "large": None}
            (self.stage / "capture.json").write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                full.report(self.stage, "amd64")

    def sdk_report(self):
        run = {"elapsedMs": 1, "scratch": 42, "capacity": 512, "output": {"bytes": 100}, "memory": {}}
        nine = {
            "mesh": full.capacity.NINE, "layers": 700, "normalized": full.capacity.NINE_OUTPUT,
            "recipe": {"private": "not-for-logs"}, "estimates": {}, "warnings": ["orca.1000C001"],
            "runs": [run, run],
        }
        job = {
            "settings": "1" * 64, "normalized": "2" * 64, "recipe": {}, "warnings": [],
            "estimates": {}, "raw": [], "resources": {},
        }
        return {
            "variant": "segmented", "status": "blocked", "closed": 36, "peakBytes": 12,
            "clientSha256": "a" * 64, "buildSha256": "b" * 64, "browser": "fixture",
            "jobs": dict.fromkeys(native_engines.ORCA_JOBS, job), "artifacts": full.artifacts.reviewed("segmented"),
            "capacity": {"nine": nine, "wide": job | {"runs": [run]}, "deadline": {},
                         "standard": {"failures": {"nine": "timeout"}}, "refusals": {}},
        }

    def test_receipts_separate_cpu_specific_drivers_from_shared_sdk_results(self):
        report = self.sdk_report()
        nine = report["capacity"]["nine"]
        shared, local = [], []
        for arch in ("amd64", "arm64"):
            report["platform"] = "linux/" + arch
            report["capacity"]["native"] = self.drivers(arch)
            with redirect_stdout(io.StringIO()) as output:
                sdk, native = native_engines.record_orca(report, arch, True)
            self.assertNotIn("not-for-logs", output.getvalue())
            shared.append(sdk)
            local.append(native)
            nine["runs"][0]["elapsedMs"] += 10
            with self.assertRaises(ValueError):
                native_engines.orca(report, arch)
        self.assertEqual(shared[0], shared[1])
        self.assertNotEqual(local[0], local[1])
        nine["normalized"] = "3" * 64
        self.assertNotEqual(shared[0], native_engines.orca(report, "arm64", full=True))
        del report["capacity"]["native"]["reference"]
        with self.assertRaises(ValueError):
            native_engines.record_orca(report, "arm64", True)

    def sections_pair(self):
        # contentDigest of the two ordered pin objects from browser.mjs.
        manifests = {
            "segmented": "f40c4c708e425789cfb619eaf98b37df85cb2a9ad3271abb930c00fdcfaf04d9",
            "sections": "aa8f86a41f3847501662623df03f37d336edd1f88e7e5b31e152592512a6f80f",
        }
        reports = {}
        for variant, manifest in manifests.items():
            files = full.artifacts.reviewed(variant)
            report = self.sdk_report()
            report.update(variant=variant, artifacts=files, platform="linux/amd64", closed=full.WORKERS[variant])
            resources = report["capacity"]
            resources["native"] = self.drivers("amd64")
            build = {"artifactSha256": files["plate.wasm"], "adapterSha256": files["test.worker.js"],
                     "manifestSha256": manifest, "runtime": "wasm32-serial"}
            for row in (*report["jobs"].values(), resources["wide"], resources["nine"]):
                row["recipe"] = {"plateSha256": "1" * 64, "selection": {"build": build.copy()}}
            reports[variant] = report
        reports["sections"]["capacity"]["sections"] = {
            "nine": {"calls": 12591, "checks": 126, "hits": 12276, "generations": 315},
            "wide": {"calls": 81, "checks": 18, "hits": 0, "generations": 81},
        }
        reports["sections"]["capacity"]["scratchProbe"] = {
            "failure": "limit", "firstPassScratchRefused": True, "scratchLimit": 8388608,
            "outputLimit": 524288, "timeoutMs": 900000, "scratchBytes": 8388000,
            "firstPassBytes": 8126000, "postBytes": 0, "refusedGrowth": 1024, "lastProgress": 92,
        }
        return reports

    def test_sections_receipt_keeps_both_identities_and_work_not_elapsed_times(self):
        reports = self.sections_pair()
        with redirect_stdout(io.StringIO()) as output:
            shared, local = native_engines.record_sections(reports, "amd64")
            reports["sections"]["capacity"]["nine"]["runs"][0]["elapsedMs"] += 20
            self.assertEqual(native_engines.record_sections(reports, "amd64"), (shared, local))
        self.assertIn("section work", output.getvalue())
        self.assertNotEqual(shared["sections"]["artifacts"], shared["segmented"]["artifacts"])
        self.assertEqual(shared["sections"]["sections"]["nine"]["generations"], 315)
        with self.assertRaises(ValueError):
            native_engines.record_sections({"sections": reports["sections"]}, "amd64")

    def test_workload_receipt_is_distinct_from_the_historical_watchdog(self):
        report = self.sections_pair()["sections"]
        resources = report["capacity"]
        for key in ("deadline", "scratchProbe"):
            del resources[key]
        del resources["standard"]["failures"]["nine"]
        resources["downloadMs"] = [55_000, 62_000]
        resources["envelope"] = {
            "budget": full.envelope.BUDGET, "containerBytes": full.envelope.MEMORY,
            "outputBytes": 100, "scratchBytes": 42, "finalBlockBytes": 8,
        }

        def record():
            with redirect_stdout(io.StringIO()):
                return native_engines.record_orca(report, "amd64", True, "sections", workload=True)

        shared, local = record()
        self.assertEqual(shared["envelope"], resources["envelope"])
        self.assertNotIn("downloadMs", shared)
        resources["downloadMs"] = [60_000, 120_000]
        self.assertEqual(record(), (shared, local))
        for change in ({"downloadMs": [1, 120_001]}, {"deadline": {}}, {"scratchProbe": {}},
                       {"standard": {"failures": {"nine": "timeout"}}}):
            with patch.dict(resources, change), self.assertRaises(ValueError):
                record()
        for key in ("containerBytes", "budget", "finalBlockBytes", "outputBytes", "scratchBytes"):
            with patch.dict(resources["envelope"], {key: 0}), self.assertRaises(ValueError):
                record()

    def test_sections_cannot_replace_recipe_fields_outputs_or_refusals(self):
        reports = self.sections_pair()
        for path, value in (
            ("closed", 36),
            ("capacity.scratchProbe.refusedGrowth", 608), ("capacity.scratchProbe.timeoutMs", 60000),
            ("capacity.scratchProbe.failure", "timeout"), ("capacity.scratchProbe.firstPassBytes", 0),
            ("clientSha256", "c" * 64), ("jobs.pair.normalized", "d" * 64),
            ("jobs.original.settings", "f" * 64), ("jobs.original.recipe.plateSha256", "0" * 64),
            ("capacity.nine.recipe.selection.build.runtime", "other"),
            ("capacity.wide.recipe.selection.build.manifestSha256", "e" * 64),
            ("capacity.nine.estimates", {"seconds": 1}), ("capacity.wide.warnings", ["other"]),
            ("capacity.standard.failures.nine", "limit"), ("capacity.sections.nine.generations", 1),
        ):
            changed = deepcopy(reports)
            *keys, field = path.split(".")
            target = changed["sections"]
            for key in keys:
                target = target[key]
            target[field] = value
            with self.subTest(path=path), redirect_stdout(io.StringIO()), self.assertRaises(ValueError):
                native_engines.record_sections(changed, "amd64")
