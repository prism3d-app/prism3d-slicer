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

    def test_receipts_separate_cpu_specific_drivers_from_shared_sdk_results(self):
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
        report = {
            "variant": "segmented", "status": "blocked", "closed": 36, "peakBytes": 12,
            "clientSha256": "a" * 64, "buildSha256": "b" * 64, "browser": "fixture",
            "jobs": dict.fromkeys(native_engines.ORCA_JOBS, job), "artifacts": full.artifacts.reviewed("segmented"),
            "capacity": {"nine": nine, "wide": job | {"runs": [run]}, "deadline": {},
                         "standard": {"failures": {"nine": "timeout"}}, "refusals": {}},
        }
        shared, local = [], []
        for arch in ("amd64", "arm64"):
            report["platform"] = "linux/" + arch
            report["capacity"]["native"] = self.drivers(arch)
            with redirect_stdout(io.StringIO()) as output:
                sdk, native = native_engines.record_orca(report, arch, True)
            self.assertNotIn("not-for-logs", output.getvalue())
            shared.append(sdk)
            local.append(native)
            run["elapsedMs"] += 10
            with self.assertRaises(ValueError):
                native_engines.orca(report, arch)
        self.assertEqual(shared[0], shared[1])
        self.assertNotEqual(local[0], local[1])
        nine["normalized"] = "3" * 64
        self.assertNotEqual(shared[0], native_engines.orca(report, "arm64", full=True))
        del report["capacity"]["native"]["reference"]
        with self.assertRaises(ValueError):
            native_engines.record_orca(report, "arm64", True)
