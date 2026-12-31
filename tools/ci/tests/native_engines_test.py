"""No Docker needed: exercise the receipts that cross native runner boundaries."""

import json
import os
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from importlib import import_module
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from qualification.comparisons.provenance import pins
from tools.ci.native_engines import PRUSA_FILES, compare, orca, orca_build, prusa, receipt, record_orca


def builds():
    return {
        f"{arch}_{replica}": receipt(arch, replica, f"host-{arch}-{replica}", "a" * 64, arch * 2)
        for arch in ("amd64", "arm64")
        for replica in ("first", "repeat")
    }


class NativeReplays(unittest.TestCase):
    def test_proposals_require_complete_build_records_and_the_frozen_catalog(self):
        build = import_module("engines.orca-adapter.upstream")
        artifacts = import_module("engines.orca-adapter.artifacts")
        for engine, names in (("orca-reference", build.NATIVE_FILES), ("orca-sdk-build", artifacts.FILES)):
            sdk = engine == "orca-sdk-build"
            records = {name: build.CATALOG if name.endswith("catalog.json") else f"{i:064x}"
                       for i, name in enumerate(names)}
            proposal = "".join(f"{digest}  {name}\n" for name, digest in records.items())
            portable, native = orca_build(proposal, sdk)
            self.assertEqual(portable if sdk else native, records)
            self.check_output(engine, proposal, portable, native)
            for bad in ("", proposal[1:], proposal * 2, proposal.replace(build.CATALOG, "a" * 64)):
                with self.subTest(engine=engine, text=bad), self.assertRaises(ValueError):
                    orca_build(bad, sdk)

    def test_distinct_native_builds_same_portable_input(self):
        reports = builds()
        self.assertIn("4 independent", compare(reports, True))
        first = {key: value for key, value in reports.items() if key.endswith("_first")}
        self.assertIn("2 independent", compare(first, False))
        with self.assertRaises(ValueError):
            compare(first, True)

    def test_missing_or_substituted_runs_cannot_complete_the_matrix(self):
        for key in builds():
            reports = builds()
            del reports[key]
            with self.subTest(key=key), self.assertRaises(ValueError):
                compare(reports, True)
        reports = builds()
        for replacement in (
            "",
            reports["arm64_repeat"],
            reports["amd64_first"],
            receipt("amd64", "repeat", "host-arm64-first", "a" * 64, "amd64" * 2),
            receipt("amd64", "repeat", "another", "b" * 64, "amd64" * 2),
            receipt("amd64", "repeat", "another", "a" * 64, "drift"),
        ):
            with self.subTest(replacement=replacement), self.assertRaises(ValueError):
                compare({**reports, "amd64_repeat": replacement}, True)

    def test_both_cpus_must_agree_even_if_each_is_reproducible(self):
        reports = builds()
        for replica in ("first", "repeat"):
            reports[f"arm64_{replica}"] = receipt("arm64", replica, replica, "b" * 64, "arm64" * 2)
        with self.assertRaises(ValueError):
            compare(reports, True)

    def test_prusa_requires_pristine_source_and_both_compiler_outputs(self):
        from engines.prusaslicer.profiles import CATALOG

        source = pins(Path("engines/prusaslicer/inputs.sha256"))["source.tgz"]
        digests = [source, CATALOG, "1" * 64, "2" * 64, "3" * 64]
        rows = [f"{digest}  {name}" for name, digest in zip(PRUSA_FILES, digests, strict=True)]
        portable, native = prusa("\n".join(rows))
        self.assertEqual(list(portable), [*PRUSA_FILES[:2], PRUSA_FILES[-1]])
        self.assertEqual(list(native), list(PRUSA_FILES[2:4]))
        self.check_output("prusa-stock", "\n".join(rows), portable, native)
        for bad in (rows[:-1], rows + rows[:1], rows[::-1], ["bad  prusa-check", *rows[1:]]):
            with self.assertRaises(ValueError):
                prusa("\n".join(bad))

    def test_orca_compares_semantics_not_timestamps_or_resource_noise(self):
        artifacts = import_module("engines.orca-adapter.artifacts")
        fixture = {name: f"{i:064x}" for i, name in enumerate(artifacts.FILES)}
        self.enterContext(patch.object(artifacts, "reviewed", return_value=fixture))
        row = {
            "normalized": "1" * 64, "settings": "2" * 64,
            "warnings": [{"code": "orca.1000C001", "message": "not-for-logs"}],
            "estimates": {"grams": 1.0, "seconds": 30},
            "raw": [{"bytes": 42, "sha256": "3" * 64}, {"bytes": 42, "sha256": "4" * 64}],
            "recipe": {"selection": {"format": "gcode", "private": "not-for-logs"}},
            "resources": {
                "first": {"firstProgressMs": 100, "downloadMs": 1100, "scratchBytes": 256, "capacity": 2048},
                "repeat": {"firstProgressMs": 70, "downloadMs": 900, "scratchBytes": 249, "capacity": 2048},
            },
        }
        result = {
            "platform": "linux/amd64", "status": "blocked", "variant": "upstream",
            "artifacts": fixture, "releaseDifferences": ["original"],
            "clientSha256": "5" * 64, "buildSha256": "8" * 64,
            "browser": "fixture", "peakBytes": 123, "closed": 33,
            "jobs": {name: deepcopy(row) for name in ("original", "moved", "south", "west", "pair", "second", "fine")},
            "capacity": {"native": None, "wide": {
                "normalized": "6" * 64, "estimates": {}, "warnings": [], "runs": [{"elapsedMs": 20}],
            }},
        }
        expected = orca(result, "amd64")
        with redirect_stdout(StringIO()) as output:
            self.assertEqual(record_orca(result, "amd64"), (expected, result["buildSha256"]))
        stdout = output.getvalue()
        self.assertEqual(json.loads(stdout.splitlines()[0])["releaseDifferences"], ["original"])
        self.assertNotIn("not-for-logs", stdout)
        jobs = [json.loads(line) for line in stdout.splitlines() if line.startswith('{"job"')]
        self.assertEqual({job["job"] for job in jobs}, set(result["jobs"]))
        for job in jobs:
            self.assertEqual(job["settingsSha256"], row["settings"])
            self.assertEqual(job["resources"], row["resources"])
            self.assertEqual(job["outputBytes"], [42, 42])
            self.assertEqual(job["normalized"], row["normalized"])
            self.assertEqual(job["warningCodes"], ["orca.1000C001"])
        result["peakBytes"] += 10
        result["jobs"]["original"]["resources"]["repeat"]["downloadMs"] += 12
        result["jobs"]["original"]["raw"][0]["sha256"] = "7" * 64
        self.assertEqual(orca(result, "amd64"), expected)
        for field in ("warnings", "estimates", "normalized", "settings", "recipe"):
            changed = deepcopy(result)
            changed["jobs"]["pair"][field] = "changed"
            self.assertNotEqual(orca(changed, "amd64"), expected)
        for change in ({"variant": "extent"}, {"status": "match"}, {"platform": "linux/arm64"}, {"jobs": {}},
                       {"artifacts": {}}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                orca({**result, **change}, "amd64")

    def check_output(self, engine, text, portable, native):
        with TemporaryDirectory() as folder:
            dest = Path(folder) / "output"
            run = subprocess.run(
                [sys.executable, "-B", "-m", "tools.ci.native_engines", "record", engine, "amd64", "first"],
                env={**os.environ, "GITHUB_OUTPUT": str(dest), "RUNNER_NAME": "runner-a"},
                input=text, text=True, capture_output=True, check=True,
            )
            expected = receipt("amd64", "first", "runner-a", portable, native)
            self.assertEqual(dest.read_text(), f"amd64_first={expected}\n")
            return run.stdout
