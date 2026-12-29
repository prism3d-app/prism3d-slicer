"""Local update preflight. No package writes, approvals, signing or deployment."""

import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass
from uuid import uuid4


@dataclass(frozen=True)
class Package:
    distribution: str
    sha256: str


@dataclass(frozen=True)
class Candidate:
    package: Package
    commit: str
    offer: str  # source manifest, including adapter, patches, flags and toolchain
    notices: str
    scope: str  # fixture, settings, profile chains, target, nozzle and output
    native: str
    serial: str
    threaded: str | None = None

    def workers(self) -> dict[str, str]:
        variants = {"serial": self.serial}
        if self.threaded is not None:
            variants["threaded"] = self.threaded
        return variants


@dataclass(frozen=True)
class SourceReview:
    candidate: Candidate
    checked_manifest: bytes
    checked_notices: bytes
    redistribution_cleared: bool
    no_proprietary_dependencies: bool


@dataclass(frozen=True)
class Request:
    rollback: Package
    candidate: Candidate
    run: str
    variant: str


@dataclass(frozen=True)
class Build:
    request: Request
    artifact: bytes


@dataclass(frozen=True)
class Qualification:
    request: Request
    report: bytes
    imports_reviewed: bool
    passed: bool


def digest(data: bytes) -> str:
    if not isinstance(data, bytes) or not data:
        raise ValueError("Missing evidence bytes")
    return hashlib.sha256(data).hexdigest()


def check_rollback(current: Package, rollback: bytes, replacement: Package) -> None:
    if (
        not current.distribution.strip()
        or current.distribution != replacement.distribution
    ):
        raise ValueError("Wrong distribution")
    if digest(rollback) != current.sha256 or current == replacement:
        raise ValueError("Missing exact rollback package or unchanged candidate")


def check_pins(proposal: Candidate) -> None:
    if not re.fullmatch("[0-9a-f]{40}", proposal.commit):
        raise ValueError("Expected full source revision")
    artifacts = [proposal.native, *proposal.workers().values()]
    if len(set(artifacts)) != len(artifacts):
        raise ValueError("Each build variant requires its own artifact")
    pins = [proposal.package.sha256, proposal.scope, *artifacts]
    if not all(re.fullmatch("[0-9a-f]{64}", pin) for pin in pins):
        raise ValueError("Missing package, build or qualification scope pin")


def check_source_review(proposal: Candidate, review: SourceReview) -> None:
    if (
        review.candidate != proposal
        or digest(review.checked_manifest) != proposal.offer
        or digest(review.checked_notices) != proposal.notices
        or review.redistribution_cleared is not True
        or review.no_proprietary_dependencies is not True
    ):
        raise ValueError("Source, dependency or notice review missing or stale")


def rebuild(
    request: Request, expected: str, build: Callable[[Request], Build]
) -> Build:
    result = build(request)
    if result.request != request or digest(result.artifact) != expected:
        raise ValueError(f"Stale or changed {request.variant} build")
    return result


def review_update(
    current: Package,
    rollback: bytes,
    proposal: Candidate,
    review: SourceReview,
    *,
    build: Callable[[Request], Build],
    qualify: Callable[[Build, Build], Qualification],
) -> tuple[Qualification, ...]:
    """Run trusted producers now. Never accept caller-supplied historical build passes."""
    check_rollback(current, rollback, proposal.package)
    check_pins(proposal)
    check_source_review(proposal, review)
    run = uuid4().hex
    native = rebuild(Request(current, proposal, run, "native"), proposal.native, build)
    results = []
    for variant, pin in proposal.workers().items():
        worker = rebuild(Request(current, proposal, run, variant), pin, build)
        result = qualify(native, worker)
        if (
            result.request != worker.request
            or result.passed is not True
            or result.imports_reviewed is not True
            or not isinstance(result.report, bytes)
            or not result.report.strip()
        ):
            raise ValueError(f"Missing, stale or failed {variant} qualification")
        results.append(result)
    return tuple(results)
