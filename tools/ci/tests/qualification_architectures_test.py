"""Synthetic runner observations and reduced exports, not engine evidence."""

import json
import unittest
from copy import deepcopy
from dataclasses import replace

from qualification.comparisons import architectures as arch
from qualification.comparisons import gate, orca, u1
from tools.ci.tests.qualification_test import decode, fixture

REVISION = "1" * 40
TARGET = "wasm32-serial"
REVIEWED = arch.Candidate(REVISION, TARGET, gate.sha(b"wasm"), gate.sha(b"worker"))


def pins(cpu, distribution):
    subject = gate.Subject(
        distribution,
        "test",
        "2" * 40,
        "fixture",
        400,
        gate.sha(b"profiles"),
        gate.sha(b"mesh"),
        "gcode",
        orca.FEATURES,
    )
    recipe = gate.sha(cpu.encode())
    native = gate.Build(f"core/{cpu}", gate.sha(f"native/{cpu}".encode()), recipe)
    worker = gate.Build(f"chromium/{cpu}", REVIEWED.wasm_sha256, recipe)
    return gate.Case(
        subject,
        native,
        worker,
        gate.sha(decode(fixture()).normalized),
        gate.sha(b"settings"),
        65536,
    )


def exercise(cpu, case):
    def build(index):
        measured = arch.Candidate.measure(REVISION, TARGET, b"wasm", b"worker")
        return arch.Job(
            cpu,
            f"host-{cpu}-{index}",
            f"job-{cpu}-{index}",
            True,
            measured,
            case.browser.recipe_sha256,
            True,
        )

    first, second = build(1), build(2)
    native = gate.Capture(case.subject, case.native, fixture(), b"settings", ())
    worker = replace(native, build=case.browser)
    # Timestamp-only drift is not a semantic failure or a rebuild.
    repeat = replace(worker, output=fixture().replace(b"00:00:00", b"00:00:01"))
    row = u1.comparison(case, native, worker, repeat, "original")
    resources = gate.Resources(
        case.browser,
        frozenset([case.subject]),
        gate.sha(f"limits/{cpu}".encode()),
        True,
    )
    return arch.Report(first, (first, second), {"core": row}, resources)


class Qualification(unittest.TestCase):
    def setUp(self):
        self.required = {
            cpu: {"core": pins(cpu, "control")} for cpu in ("arm64", "amd64")
        }
        self.arm, self.amd = (
            exercise(cpu, rows["core"]) for cpu, rows in self.required.items()
        )

    def blocked(self, *reports):
        decision = arch.qualify(REVIEWED, self.required, reports)
        self.assertEqual(decision["qualification"], "blocked")
        self.assertTrue(decision["blocked"])

    def test_each_distribution_needs_both_cpus_even_after_a_local_match(self):
        for name in (
            "OrcaSlicer",
            "Snapmaker Orca",
            "ELEGOO Slicer",
            "Bambu Studio",
            "PrusaSlicer",
        ):
            with self.subTest(distribution=name):
                self.required = {
                    cpu: {"core": pins(cpu, name)} for cpu in ("arm64", "amd64")
                }
                arm, amd = (
                    exercise(cpu, rows["core"]) for cpu, rows in self.required.items()
                )
                local = gate.assess(
                    self.required["arm64"], arm.comparisons, arm.resources
                )
                self.assertEqual(local["status"], "match")
                self.assertEqual(local["qualification"], "blocked")
                self.blocked(arm)
                self.blocked(amd)
                result = arch.qualify(REVIEWED, self.required, (amd, arm))
                self.assertEqual(result["qualification"], "match")
                self.assertEqual(set(result["reports"]), {"arm64", "amd64"})
                self.assertFalse(arm.comparisons["core"]["rawRepeatable"])
                json.dumps(result, allow_nan=False)

    def test_missing_repeated_mislabeled_or_emulated_reports(self):
        self.blocked()
        self.blocked(self.arm, self.arm)
        self.blocked(self.arm, self.amd, self.amd)
        for change in (
            {"architecture": "x64"},
            {"native_linux": False},
            {"native_linux": 1},
            {"job_id": ""},
            {"job_id": "job 1"},
            {"runner_id": " "},
            {"job_id": self.arm.job.job_id},
            {"runner_id": self.arm.job.runner_id},
        ):
            with self.subTest(change=change):
                job = replace(self.amd.job, **{"job_id": "comparison", **change})
                self.blocked(self.arm, replace(self.amd, job=job))

    def test_two_independent_clean_builds_per_host_architecture(self):
        first, second = self.amd.builds
        for builds in (
            (),
            (first,),
            (first, first),
            (first, second, second),
            (first, replace(second, runner_id=first.runner_id)),
            (first, replace(second, job_id=first.job_id)),
            (first, replace(second, clean_build=False)),
            (first, replace(second, native_linux=False)),
            (first, replace(second, architecture="arm64")),
            (first, replace(second, recipe_sha256=gate.sha(b"other"))),
            (first, replace(second, job_id=self.arm.builds[1].job_id)),
        ):
            with self.subTest(builds=builds):
                self.blocked(self.arm, replace(self.amd, builds=builds))

    def test_changed_build_or_comparison_cannot_repin_the_candidate(self):
        first, second = self.amd.builds
        for field, value in (
            ("revision", "a" * 40),
            ("target", "threaded"),
            ("worker_sha256", gate.sha(b"alternate")),
            ("wasm_sha256", gate.sha(b"new")),
        ):
            with self.subTest(field=field):
                changed = replace(REVIEWED, **{field: value})
                other = replace(second, candidate=changed)
                self.blocked(self.arm, replace(self.amd, builds=(first, other)))
                job = replace(first, job_id="comparison", candidate=changed)
                self.blocked(self.arm, replace(self.amd, job=job))

    def test_matching_hosts_still_need_one_scope_and_distinct_controls(self):
        case = self.required["amd64"]["core"]
        arm = self.required["arm64"]["core"]
        for changed in (
            replace(case, subject=replace(case.subject, printer="other")),
            replace(case, subject=replace(case.subject, commit="a" * 40)),
            replace(case, native=arm.native),
            replace(case, limit=case.limit + 1),
        ):
            with self.subTest(changed=changed):
                self.required["amd64"] = {"core": changed}
                self.blocked(self.arm, exercise("amd64", changed))
        self.required["amd64"] = {"release": case}
        self.blocked(self.arm, self.amd)
        other = replace(case.native, runtime="other")
        self.required["amd64"] = {"core": replace(case, native=other)}
        self.blocked(self.arm, self.amd)

    def test_no_missing_reused_or_failed_resource_suite(self):
        for resource in (
            None,
            self.arm.resources,
            replace(self.amd.resources, passed=False),
            replace(self.amd.resources, subjects=frozenset()),
            replace(self.amd.resources, report_sha256=self.arm.resources.report_sha256),
        ):
            self.blocked(self.arm, replace(self.amd, resources=resource))

    def test_recheck_all_measurements_not_only_summary_labels(self):
        self.blocked(self.arm, replace(self.amd, comparisons={}))
        for change in (
            {"warnings": None},
            {"warnings": ("drift",)},
            {"bytes": 999999},
            {"settings": gate.sha(b"other")},
            {"normalized": gate.sha(b"wrong")},
        ):
            report = deepcopy(self.amd)
            report.comparisons["core"]["runs"]["repeat"].update(change)
            self.blocked(self.arm, report)
        report = deepcopy(self.amd)
        for run in report.comparisons["core"]["runs"].values():
            run["measurements"]["estimates"] = {"grams": 5}
        self.blocked(self.arm, report)
        report = deepcopy(self.arm)
        report.comparisons["core"]["status"] = "blocked"
        self.blocked(report, self.amd)
