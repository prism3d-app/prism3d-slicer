"""Combine trusted runner observations, never candidate-supplied report JSON."""

import re
from dataclasses import asdict, dataclass, replace

from . import gate

CPUS = ("arm64", "amd64")


@dataclass(frozen=True)
class Candidate:
    revision: str  # slicer checkout; Subject.commit pins the upstream distribution
    target: str
    wasm_sha256: str
    worker_sha256: str

    def __post_init__(self):
        if not re.fullmatch("[0-9a-f]{40}", self.revision) or not self.target.strip():
            raise ValueError("missing checkout revision or execution target")
        gate.check_digest(self.wasm_sha256)
        gate.check_digest(self.worker_sha256)

    @classmethod
    def measure(cls, revision: str, target: str, wasm: bytes, worker: bytes):
        return cls(revision, target, gate.sha(wasm), gate.sha(worker))


@dataclass(frozen=True)
class Job:
    """Verified host and observed inputs/outputs of a build or comparison."""

    architecture: str
    runner_id: str
    job_id: str
    native_linux: bool
    candidate: Candidate
    recipe_sha256: str
    clean_build: bool

    def verify(self, cpu: str, reviewed: Candidate, recipe: str):
        if self.architecture != cpu or self.native_linux is not True:
            raise ValueError(f"{cpu}: wrong or non-native host")
        for value in (self.runner_id, self.job_id):
            if not isinstance(value, str) or not value or value.strip() != value:
                raise ValueError(f"{cpu}: missing runner or job identity")
        if self.candidate != reviewed or self.recipe_sha256 != recipe:
            raise ValueError(f"{cpu}: changed build identity")


@dataclass(frozen=True)
class Report:
    job: Job
    builds: tuple[Job, ...]
    comparisons: dict[str, dict]
    resources: gate.Resources | None


def check_scope(reviewed: Candidate, required: dict[str, dict[str, gate.Case]]):
    if set(required) != set(CPUS):
        raise ValueError("need reviewed arm64 and amd64 matrices")
    arm, amd = (required[cpu] for cpu in CPUS)
    if not arm or arm.keys() != amd.keys():
        raise ValueError("missing or different comparison scope")
    sources = {
        (c.subject.distribution, c.subject.release, c.subject.commit)
        for c in arm.values()
    }
    if len(sources) != 1:
        raise ValueError("mixed distribution or source revision")
    if {c.native.artifact_sha256 for c in arm.values()} & {
        c.native.artifact_sha256 for c in amd.values()
    }:
        raise ValueError("reused native reference")
    for key, case in arm.items():
        check_pair(reviewed, key, case, amd[key])


def check_pair(reviewed: Candidate, key: str, arm: gate.Case, amd: gate.Case):
    # Only explicit host pins may differ, not subjects, settings, goldens or caps.
    if replace(arm, browser=amd.browser, native=amd.native) != amd:
        raise ValueError(f"different reviewed scope: {key}")
    for pin in (arm, amd):
        if pin.browser.artifact_sha256 != reviewed.wasm_sha256:
            raise ValueError(f"unreviewed WASM: {key}")


def check_jobs(reviewed: Candidate, recipe: str, report: Report):
    cpu = report.job.architecture
    report.job.verify(cpu, reviewed, recipe)
    if len(report.builds) != 2 or not all(j.clean_build is True for j in report.builds):
        raise ValueError(f"{cpu}: need two clean builds")
    first, second = report.builds
    if first.runner_id == second.runner_id or first.job_id == second.job_id:
        raise ValueError(f"{cpu}: repeated build runner or job")
    for build in report.builds:
        build.verify(cpu, reviewed, recipe)
        if build.job_id == report.job.job_id and build != report.job:
            raise ValueError(f"{cpu}: conflicting observations for one job")


def check_independence(arm: Report, amd: Report):
    left = (*arm.builds, arm.job)
    right = (*amd.builds, amd.job)
    if {j.runner_id for j in left} & {j.runner_id for j in right}:
        raise ValueError("reused runner across architectures")
    if {j.job_id for j in left} & {j.job_id for j in right}:
        raise ValueError("reused job across architectures")
    if arm.resources.report_sha256 == amd.resources.report_sha256:
        raise ValueError("reused resource report")


def check_semantics(required: dict[str, gate.Case], arm: Report, amd: Report):
    for key, case in required.items():
        reference = arm.comparisons[key]["runs"]["native"]
        for report in (arm, amd):
            row = report.comparisons[key]
            runs = row["runs"]
            raw_equal = runs["browser"]["raw"] == runs["repeat"]["raw"]
            if (
                row["rawRepeatable"] is not raw_equal
                or row["normalizedRepeatable"] is not True
            ):
                raise ValueError(f"{key}: inconsistent repeat evidence")
            for name, run in runs.items():
                check_capture(
                    case, f"{report.job.architecture}/{key}/{name}", run, reference
                )


def check_capture(case: gate.Case, name: str, run: dict, reference: dict):
    gate.check_digest(run["raw"])
    gate.check_measurements(run["effective"], run["measurements"])
    if type(run["bytes"]) is not int or not 0 < run["bytes"] <= case.limit:
        raise ValueError(f"{name}: invalid size")
    # Reapply the same rules across both native paths and all browser captures.
    problems = gate.reasons(case, name, run, reference)
    if problems:
        raise ValueError(problems[0])


def qualify(
    reviewed: Candidate,
    required: dict[str, dict[str, gate.Case]],
    reports: tuple[Report, ...],
) -> dict:
    """Check one reviewed build and complete scope. A match grants no permission."""
    try:
        check_scope(reviewed, required)
        hosts = {report.job.architecture: report for report in reports}
        if len(reports) != 2 or set(hosts) != set(CPUS):
            raise ValueError("need one native arm64 and one native amd64 report")
        for cpu in CPUS:
            report = hosts[cpu]
            cases = required[cpu]
            recipe = next(iter(cases.values())).browser.recipe_sha256
            check_jobs(reviewed, recipe, report)
            outcome = gate.assess(cases, report.comparisons, report.resources)
            if outcome["status"] != "match":
                raise ValueError(f"{cpu}: {', '.join(outcome['blocked'])}")
        check_independence(hosts["arm64"], hosts["amd64"])
        check_semantics(required["arm64"], hosts["arm64"], hosts["amd64"])
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        return {"qualification": "blocked", "blocked": [str(error)]}
    return {
        "qualification": "match",
        "blocked": [],
        "candidate": asdict(reviewed),
        "reports": {
            cpu: {
                "job": asdict(report.job),
                "builds": [asdict(build) for build in report.builds],
                "comparisons": report.comparisons,
                "resources": report.resources.report_sha256,
            }
            for cpu, report in hosts.items()
        },
    }
