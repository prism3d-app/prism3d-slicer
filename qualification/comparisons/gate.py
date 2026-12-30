"""Local comparison only. The test owner supplies the pins, not the candidate."""

import hashlib
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass


def sha(data: bytes) -> str:
    if not isinstance(data, bytes) or not data:
        raise ValueError("missing evidence bytes")
    return hashlib.sha256(data).hexdigest()


def check_digest(value: str) -> None:
    if not re.fullmatch("[0-9a-f]{64}", value):
        raise ValueError("expected a full SHA-256 digest")


@dataclass(frozen=True)
class Subject:
    distribution: str
    release: str
    commit: str
    printer: str
    nozzle_um: int
    profiles_sha256: str
    fixture_sha256: str
    format: str
    features: tuple[str, ...]

    def __post_init__(self):
        for field in (
            self.distribution,
            self.release,
            self.printer,
            self.format,
            *self.features,
        ):
            if not field.strip():
                raise ValueError("empty comparison scope")
        if not re.fullmatch("[0-9a-f]{40}", self.commit):
            raise ValueError("missing source revision")
        if type(self.nozzle_um) is not int or self.nozzle_um <= 0 or not self.features:
            raise ValueError("missing nozzle or features")
        check_digest(self.profiles_sha256)
        check_digest(self.fixture_sha256)


@dataclass(frozen=True)
class Build:
    runtime: str
    artifact_sha256: str
    recipe_sha256: str

    def __post_init__(self):
        if not self.runtime.strip():
            raise ValueError("missing runtime")
        check_digest(self.artifact_sha256)
        check_digest(self.recipe_sha256)


@dataclass(frozen=True)
class Case:
    subject: Subject
    native: Build
    browser: Build
    reference_sha256: str  # reviewed normalized export, not a result from this run
    settings_sha256: str
    limit: int

    def __post_init__(self):
        if self.native.artifact_sha256 == self.browser.artifact_sha256:
            raise ValueError("a second worker is not a native reference")
        if self.native.runtime == self.browser.runtime:
            raise ValueError("expected distinct runtimes")
        check_digest(self.reference_sha256)
        check_digest(self.settings_sha256)
        if type(self.limit) is not int or self.limit <= 0:
            raise ValueError("missing output limit")


@dataclass(frozen=True)
class Capture:
    subject: Subject
    build: Build
    output: bytes
    settings: bytes | None
    # None means unobserved. It is not equivalent to an observed quiet run.
    warnings: tuple[str, ...] | None


@dataclass(frozen=True)
class Inspection:
    normalized: bytes
    effective_sha256: str
    features: tuple[str, ...]
    measurements: dict


@dataclass(frozen=True)
class Resources:
    """Outcome of a separate, reviewed resource suite for this target."""

    browser: Build
    subjects: frozenset[Subject]
    report_sha256: str
    passed: bool

    def __post_init__(self):
        check_digest(self.report_sha256)


def check_rows(
    required: dict[str, Case], reports: dict[str, dict], browser: Build
) -> list[str]:
    blocked = []
    for key, case in required.items():
        row = reports[key]
        if case.browser != browser or row["case"] != asdict(case):
            raise ValueError(f"wrong comparison for {key}")
        if set(row["runs"]) != {"native", "browser", "repeat"}:
            raise ValueError(f"incomplete captures for {key}")
        if (
            row["status"] != "match"
            or row["reasons"]
            or not row["normalizedRepeatable"]
        ):
            blocked.append(key)
    return blocked


def assess(
    required: dict[str, Case],
    reports: dict[str, dict],
    resources: Resources | None,
) -> dict:
    """Assess one diagnostic run. Only architectures.qualify combines hosts."""
    if not required or required.keys() != reports.keys():
        raise ValueError("missing or extra comparison")
    browser = next(iter(required.values())).browser
    blocked = check_rows(required, reports, browser)
    subjects = frozenset(case.subject for case in required.values())
    if resources is None:
        blocked.append("missing resource evidence")
    elif (resources.browser, resources.subjects) != (
        browser,
        subjects,
    ) or resources.passed is not True:
        blocked.append("wrong or failed resource evidence")
    return {
        "status": "blocked" if blocked else "match",
        "blocked": blocked,
        "resources": resources.report_sha256 if resources else None,
        "qualification": "blocked",  # A single run cannot establish both CPUs.
    }


def inspect(
    case: Case, capture: Capture, build: Build, decode: Callable[[bytes], Inspection]
) -> dict:
    if capture.subject != case.subject or capture.build != build:
        raise ValueError("capture outside the pinned selection")
    if len(capture.output) > case.limit:
        raise ValueError("oversized export")
    raw = sha(capture.output)
    parsed = decode(capture.output)
    check_measurements(parsed.effective_sha256, parsed.measurements)
    return {
        "bytes": len(capture.output),
        "raw": raw,
        "normalized": sha(parsed.normalized),
        "settings": sha(capture.settings) if capture.settings is not None else None,
        "effective": parsed.effective_sha256,
        "warnings": capture.warnings,
        "features": parsed.features,
        "measurements": parsed.measurements,
    }


def check_measurements(effective: str, measurements: dict) -> None:
    check_digest(effective)
    for category in (
        "dimensions",
        "deposition",
        "travel",
        "tools",
        "temperatures",
        "estimates",
        "speeds",
    ):
        if measurements.get(category) in (None, "", [], {}):
            raise ValueError(f"missing output measurements: {category}")


def reasons(case: Case, name: str, result: dict, reference: dict) -> list[str]:
    problems = []
    if result["settings"] != case.settings_sha256:
        problems.append(f"{name}: missing or different resolved settings")
    if result["warnings"] != ():
        problems.append(f"{name}: warning or missing warning evidence")
    for feature in case.subject.features:
        if feature not in result["features"]:
            problems.append(f"{name}: missing {feature}")
    if result["normalized"] != case.reference_sha256:
        problems.append(f"{name}: export differs from reviewed reference")
    for key in ("effective", "features", "measurements"):
        if result[key] != reference[key]:
            problems.append(f"{name}: different {key}")
    return problems


def compare(
    case: Case,
    native: Capture,
    browser: Capture,
    repeat: Capture,
    decode: Callable[[bytes], Inspection],
) -> dict:
    """Exact parity except for explicitly documented decoder normalization."""
    reference = inspect(case, native, case.native, decode)
    first = inspect(case, browser, case.browser, decode)
    second = inspect(case, repeat, case.browser, decode)
    runs = {"native": reference, "browser": first, "repeat": second}
    failures = [
        item
        for name, run in runs.items()
        for item in reasons(case, name, run, reference)
    ]
    return {
        "status": "blocked" if failures else "match",
        "case": asdict(case),
        "reasons": failures,
        "runs": runs,
        "rawRepeatable": first["raw"] == second["raw"],
        "normalizedRepeatable": first["normalized"] == second["normalized"],
    }
