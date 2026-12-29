"""Synthetic producer callbacks only. No real distribution has a passing review."""

import unittest
from dataclasses import replace

from tools.ci import candidate_review as policy


class UpdateReview(unittest.TestCase):
    def setUp(self) -> None:
        self.rollback = b"previous package"
        self.current = policy.Package("fixture", policy.digest(self.rollback))
        self.candidate = policy.Candidate(
            package=policy.Package("fixture", policy.digest(b"new package")),
            commit="a" * 40,
            offer=policy.digest(b"source manifest"),
            notices=policy.digest(b"notice bundle"),
            scope=policy.digest(b"box, 400um, profile A, G-code"),
            native=policy.digest(b"native"),
            serial=policy.digest(b"serial"),
            threaded=policy.digest(b"threaded"),
        )
        self.source = policy.SourceReview(
            self.candidate,
            b"source manifest",
            b"notice bundle",
            redistribution_cleared=True,
            no_proprietary_dependencies=True,
        )
        self.builds = []

    def build(self, request):
        artifact = policy.Build(request, request.variant.encode())
        self.builds.append(artifact)
        return artifact

    def qualify(self, native, worker):
        self.assertEqual(native.artifact, b"native")
        self.assertEqual(native.request, replace(worker.request, variant="native"))
        return policy.Qualification(
            worker.request,
            b"fixture comparison " + worker.artifact,
            imports_reviewed=True,
            passed=True,
        )

    def evaluate(self, *, build=None, qualify=None):
        return policy.review_update(
            self.current,
            self.rollback,
            self.candidate,
            self.source,
            build=build or self.build,
            qualify=qualify or self.qualify,
        )

    def test_requires_fresh_native_and_all_requested_workers_each_time(self):
        reports = self.evaluate()
        self.assertEqual([r.request.variant for r in reports], ["serial", "threaded"])
        self.assertEqual(
            [b.artifact for b in self.builds], [b"native", b"serial", b"threaded"]
        )
        previous = list(self.builds)
        for old in previous:

            def reuse(request, old=old):
                return (
                    old
                    if request.variant == old.request.variant
                    else self.build(request)
                )

            with (
                self.subTest(build=old.request.variant),
                self.assertRaisesRegex(ValueError, "Stale"),
            ):
                self.evaluate(build=reuse)
        with self.assertRaisesRegex(ValueError, "qualification"):
            self.evaluate(qualify=lambda *_: reports[0])
        self.assertNotEqual(self.evaluate()[0].request.run, reports[0].request.run)

    def test_serial_only_still_needs_native_and_a_matching_report(self):
        self.candidate = replace(self.candidate, threaded=None)
        with self.assertRaisesRegex(ValueError, "review"):
            self.evaluate()
        self.source = replace(self.source, candidate=self.candidate)
        (report,) = self.evaluate()
        self.assertEqual(report.request.rollback, self.current)
        self.assertEqual([b.artifact for b in self.builds], [b"native", b"serial"])

    def test_reject_incomplete_source_review_before_any_build(self):
        valid = self.source
        for change in (
            {"checked_manifest": b"changed patch"},
            {"checked_notices": b"wrong notices"},
            {"checked_notices": b""},
            {"redistribution_cleared": False},
            {"no_proprietary_dependencies": False},
            {"candidate": replace(self.candidate, commit="b" * 40)},
        ):
            self.source = replace(valid, **change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.evaluate()
        self.assertEqual(self.builds, [])

    def test_no_fallback_or_loss_of_previous_package_on_drift(self):
        def drift(request):
            built = self.build(request)
            return (
                replace(built, artifact=b"serial")
                if request.variant == "threaded"
                else built
            )

        with self.assertRaisesRegex(ValueError, "threaded build"):
            self.evaluate(build=drift)
        self.assertEqual(self.current.sha256, policy.digest(self.rollback))
        self.assertEqual(len(self.evaluate()), 2)

    def test_reject_missing_or_reused_variant_pins(self):
        valid = self.candidate
        for pin in ("", valid.serial, valid.native):
            self.candidate = replace(valid, threaded=pin)
            self.source = replace(self.source, candidate=self.candidate)
            with self.assertRaises(ValueError):
                self.evaluate()
        self.assertEqual(self.builds, [])

    def test_reject_wrong_distribution_or_missing_rollback_before_build(self):
        current = self.current
        for self.current in (
            replace(current, distribution="other"),
            replace(current, sha256="f" * 64),
        ):
            with self.assertRaises(ValueError):
                self.evaluate()
        self.assertEqual(self.builds, [])

    def test_block_failed_incomplete_or_misbound_comparisons(self):
        def qualified(native, worker):
            result = self.qualify(native, worker)
            return corrupt(result) if worker.request.variant == "threaded" else result

        other = replace(self.candidate, scope=policy.digest(b"other nozzle"))
        for corrupt in (
            lambda r: replace(r, passed=False),
            lambda r: replace(r, imports_reviewed=False),
            lambda r: replace(r, report=b" "),
            lambda r: replace(r, request=replace(r.request, variant="serial")),
            lambda r: replace(r, request=replace(r.request, candidate=other)),
        ):
            with self.assertRaisesRegex(ValueError, "threaded qualification"):
                self.evaluate(qualify=qualified)
