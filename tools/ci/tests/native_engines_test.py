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
from tools.ci.native_engines import (
    PRUSA_FILES, compare, orca, orca_build, orca_diagnostics, prusa, receipt, record, record_orca,
)


def builds():
    return {
        f"{arch}_{replica}": receipt(arch, replica, f"host-{arch}-{replica}", "a" * 64, arch * 2)
        for arch in ("amd64", "arm64")
        for replica in ("first", "repeat")
    }


def orca_job():
    return {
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

    def reviewed_artifacts(self):
        artifacts = import_module("engines.orca-adapter.artifacts")
        fixture = {name: f"{i:064x}" for i, name in enumerate(artifacts.FILES)}
        self.enterContext(patch.object(artifacts, "reviewed", return_value=fixture))
        return fixture

    def diagnostics_report(self):
        return {
            "platform": "linux/amd64", "status": "blocked", "variant": "upstream",
            "artifacts": self.reviewed_artifacts(), "releaseDifferences": ["original"],
            "clientSha256": "5" * 64, "buildSha256": "8" * 64,
            "browser": "fixture", "peakBytes": 123, "closed": 33,
            "jobs": {name: orca_job() for name in ("original", "moved", "south", "west", "pair", "second", "fine")},
            "capacity": {"native": None, "wide": {
                "normalized": "6" * 64, "estimates": {}, "warnings": [], "runs": [{"elapsedMs": 20}],
            }},
        }

    def smoke_report(self):
        row = orca_job()
        row["resources"]["retry"] = row["resources"].pop("repeat")
        return {
            "platform": "linux/amd64", "status": "smoke-pass", "variant": "upstream",
            "artifacts": self.reviewed_artifacts(), "clientSha256": "5" * 64, "buildSha256": "8" * 64,
            "browser": "fixture", "peakBytes": 123, "closed": 3, "jobs": {"generic": row},
            "refusal": {"failure": "limit", "refusedOutput": 42},
        }

    def test_orca_diagnostics_compares_semantics_not_timestamps_or_resource_noise(self):
        result = self.diagnostics_report()
        row = result["jobs"]["original"]
        expected = orca_diagnostics(result, "amd64")
        with redirect_stdout(StringIO()) as output:
            self.assertEqual(record_orca(result, "amd64", diagnostics=True), (expected, result["buildSha256"]))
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
        self.assertEqual(orca_diagnostics(result, "amd64"), expected)
        for field in ("warnings", "estimates", "normalized", "settings", "recipe"):
            changed = deepcopy(result)
            changed["jobs"]["pair"][field] = "changed"
            self.assertNotEqual(orca_diagnostics(changed, "amd64"), expected)
        for change in ({"variant": "extent"}, {"status": "match"}, {"platform": "linux/arm64"}, {"jobs": {}},
                       {"artifacts": {}}, {"capacity": {"native": {}}}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                orca_diagnostics({**result, **change}, "amd64")

    def test_orca_smoke_shares_semantics_and_refusal_but_not_local_measurements(self):
        smoke = self.smoke_report()
        expected = orca(smoke, "amd64")
        second = deepcopy(smoke)
        second.update(platform="linux/arm64", peakBytes=999, buildSha256="9" * 64)
        row = second["jobs"]["generic"]
        row["resources"]["retry"].update(downloadMs=1200, scratchBytes=321, capacity=4096)
        row["raw"][0]["sha256"] = "7" * 64
        self.assertEqual(orca(second, "arm64"), expected)
        self.assertEqual(expected["refusal"], smoke["refusal"])
        self.assertEqual(set(expected["jobs"]), {"generic"})
        for field, value in (
            ("warnings", []), ("estimates", {}), ("normalized", "a" * 64),
            ("settings", "b" * 64), ("recipe", {"selection": {"format": "3mf"}}),
        ):
            changed = deepcopy(second)
            changed["jobs"]["generic"][field] = value
            with self.subTest(field=field):
                self.assertNotEqual(orca(changed, "arm64"), expected)
        second["refusal"]["refusedOutput"] = 43
        for output in row["raw"]:
            output["bytes"] = 43
        for changed in (second, {**smoke, "clientSha256": "c" * 64}, {**smoke, "browser": "different"}):
            self.assertNotEqual(orca(changed, changed["platform"].split("/")[1]), expected)

    def test_orca_smoke_requires_the_generic_job_and_exact_refusal_evidence(self):
        smoke = self.smoke_report()
        row = smoke["jobs"]["generic"]
        for update in (
            {"platform": "linux/arm64"}, {"variant": "extent"}, {"status": "blocked"}, {"closed": 2},
            {"artifacts": {}}, {"capacity": {}}, {"releaseDifferences": []}, {"jobs": {}},
            {"jobs": {"generic": row, "second": row}}, {"jobs": {"second": row}},
            {"jobs": {"generic": {**row, "resources": {"first": row["resources"]["first"]}}}},
            {"jobs": {"generic": {**row, "raw": row["raw"][:1]}}},
            {"refusal": {"failure": "internal", "refusedOutput": 42}},
            {"refusal": {"failure": "limit"}},
            *({"refusal": {"failure": "limit", "refusedOutput": n}} for n in (0, -1, 42.0, "42", 43)),
        ):
            with self.subTest(update=update), self.assertRaises(ValueError):
                orca({**smoke, **update}, "amd64")
        for index, n in ((0, 43), (1, 43), (0, 42.0), (1, 42.0)):
            changed = deepcopy(smoke)
            changed["jobs"]["generic"]["raw"][index]["bytes"] = n
            with self.subTest(index=index, n=n), self.assertRaises(ValueError):
                orca(changed, "amd64")
        # bool equals 1 in Python but is not byte-count evidence.
        smoke["refusal"]["refusedOutput"] = True
        for output in row["raw"]:
            output["bytes"] = 1
        with self.assertRaises(ValueError):
            orca(smoke, "amd64")

    def test_orca_recorder_requires_the_report_for_its_selected_mode(self):
        smoke = self.smoke_report()
        diagnostics = {**self.diagnostics_report(), "releaseDifferences": []}
        for engine, report, validator in (
            ("orca-sdk", smoke, orca), ("orca-sdk-diagnostics", diagnostics, orca_diagnostics),
        ):
            with self.subTest(engine=engine), TemporaryDirectory() as folder:
                dest = Path(folder) / "output"
                with patch.dict(os.environ, GITHUB_OUTPUT=str(dest), RUNNER_NAME="runner-a"):
                    wrong_report = diagnostics if engine == "orca-sdk" else smoke
                    for text in ("", "{}", json.dumps(wrong_report)):
                        with patch.object(sys, "stdin", StringIO(text)), self.assertRaises((KeyError, ValueError)):
                            record(engine, "amd64", "first")
                        self.assertFalse(dest.exists())
                    with patch.object(sys, "stdin", StringIO(json.dumps(report))), redirect_stdout(StringIO()) as output:
                        record(engine, "amd64", "first")
                expected = receipt("amd64", "first", "runner-a", validator(report, "amd64"), report["buildSha256"])
                self.assertEqual(dest.read_text(), f"amd64_first={expected}\n")
                self.assertNotIn("buildOnly", output.getvalue())
                self.assertNotIn("not-for-logs", output.getvalue())
                first = json.loads(output.getvalue().splitlines()[0])
                if engine == "orca-sdk":
                    self.assertEqual(first["refusal"], smoke["refusal"])
                    self.assertNotIn("releaseDifferences", first)
                    self.assertNotIn("wide elapsed ms", output.getvalue())
                else:
                    self.assertEqual(first["releaseDifferences"], [])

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
