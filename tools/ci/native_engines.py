"""Compare fresh native builds and replays at one checkout. Never qualify a build."""

import json
import os
import sys
from importlib import import_module
from pathlib import Path

from qualification.comparisons.gate import check_digest, sha
from qualification.comparisons.provenance import UPSTREAM, identity, pins

ARCHES = ("amd64", "arm64")
PRUSA_FILES = (
    "source.tgz", "resources/profiles/PrusaResearch.ini", "toolchain.tsv",
    "upstream-native.o", "upstream-wasm.o",
)
ORCA_DIAGNOSTIC_JOBS = {"original", "moved", "south", "west", "pair", "second", "fine"}
ORCA_JOB_SEMANTICS = ("recipe", "settings", "normalized", "estimates", "warnings")
ORCA_LOG_FIELDS = ("platform", "buildSha256", "clientSha256", "artifacts", "peakBytes", "closed")


def prusa(report):
    """Compare pristine source and WASM object, not the retired planner builds."""
    rows = [line.split("  ", 1) for line in report.splitlines()]
    if tuple(name for _, name in rows) != PRUSA_FILES:
        raise ValueError("incomplete Prusa stock build")
    for digest, _ in rows:
        check_digest(digest)
    measured = {name: digest for digest, name in rows}
    catalog = import_module("engines.prusaslicer.profiles").CATALOG
    source = pins(Path("engines/prusaslicer/inputs.sha256"))["source.tgz"]
    if measured[PRUSA_FILES[0]] != source or measured[PRUSA_FILES[1]] != catalog:
        raise ValueError("wrong Prusa source or catalog")
    return (
        {name: measured[name] for name in (*PRUSA_FILES[:2], "upstream-wasm.o")},
        {name: measured[name] for name in ("toolchain.tsv", "upstream-native.o")},
    )


def orca_build(report, sdk):
    build = import_module("engines.orca-adapter.upstream")
    artifacts = import_module("engines.orca-adapter.artifacts")
    records = build.identities(report, artifacts.FILES if sdk else build.NATIVE_FILES)
    if records["catalog.json" if sdk else "/resources/catalog.json"] != build.CATALOG:
        raise ValueError("wrong Orca catalog")
    if sdk:
        return records, {"source": UPSTREAM}
    return {"source": UPSTREAM, "catalog": build.CATALOG}, records


def orca_portable(report, arch, status, jobs):
    if (
        report["platform"] != f"linux/{arch}"
        or report["variant"] != "upstream"
        or report["status"] != status
    ):
        raise ValueError("wrong native Orca SDK replay")
    artifacts = import_module("engines.orca-adapter.artifacts")
    if report["artifacts"] != artifacts.reviewed():
        raise ValueError("different Orca artifacts")
    if report["jobs"].keys() != jobs:
        raise ValueError("incomplete Orca matrix")
    check_digest(report["clientSha256"])
    check_digest(report["buildSha256"])
    return {
        "artifacts": report["artifacts"],
        "client": report["clientSha256"],
        "browser": report["browser"],
        "jobs": {
            name: {key: row[key] for key in ORCA_JOB_SEMANTICS}
            for name, row in report["jobs"].items()
        },
    }


def orca(report, arch):
    """Compare SDK smoke semantics across hosts, not raw timestamps or running times."""
    if (
        report.keys() != {*ORCA_LOG_FIELDS, "status", "variant", "browser", "jobs", "refusal"}
        or type(report["closed"]) is not int or report["closed"] != 4
        or type(report["peakBytes"]) is not int or report["peakBytes"] <= 0
    ):
        raise ValueError("invalid Orca smoke report")
    portable = orca_portable(report, arch, "smoke-pass", {"generic"})
    row = report["jobs"]["generic"]
    if row.keys() != {*ORCA_JOB_SEMANTICS, "raw", "resources"} or row["resources"].keys() != {"first", "retry"}:
        raise ValueError("incomplete Orca smoke job")
    check_digest(row["settings"])
    check_digest(row["normalized"])
    refusal = report["refusal"]
    check_smoke_downloads(row["raw"], smoke_refused_size(refusal))
    return {**portable, "refusal": refusal}


def smoke_refused_size(refusal):
    if (
        refusal.keys() != {"failure", "refusedOutput"}
        or refusal["failure"] != "limit"
        or type(refusal["refusedOutput"]) is not int
        or refusal["refusedOutput"] <= 0
    ):
        raise ValueError("invalid Orca smoke output refusal")
    return refusal["refusedOutput"]


def check_smoke_downloads(outputs, expected_bytes):
    if not isinstance(outputs, list) or len(outputs) != 2:
        raise ValueError("invalid Orca smoke output refusal evidence: expected two downloads")
    for output in outputs:
        if (
            output.keys() != {"bytes", "sha256"}
            or type(output["bytes"]) is not int
            or output["bytes"] != expected_bytes
        ):
            raise ValueError("Orca smoke refusal did not match both completed outputs")
        check_digest(output["sha256"])


def orca_diagnostics(report, arch):
    """Keep the full replay separate from smoke, and blocked even on agreement."""
    portable = orca_portable(report, arch, "blocked", ORCA_DIAGNOSTIC_JOBS)
    if report["capacity"]["native"] is not None:
        raise ValueError("wrong native Orca SDK replay")
    wide = report["capacity"]["wide"]
    return {**portable, "wide": {key: wide[key] for key in ("normalized", "estimates", "warnings")}}


def receipt(arch, replica, runner, portable, native):
    # Only fixed labels and digests cross jobs, never files, raw captures or settings.
    return ":".join((
        arch, replica, sha(runner.encode()),
        identity({"portable": portable}), identity({"native": native}),
    ))


def read_receipt(outputs, arch, replica):
    key = f"{arch}_{replica}"
    fields = outputs.get(key, "").split(":")
    if len(fields) != 5 or fields[:2] != [arch, replica]:
        raise ValueError(f"missing or misplaced {key} evidence")
    for digest in fields[2:]:
        check_digest(digest)
    return fields[2:]


def compare(outputs, repeat):
    hosts = set()
    portable = set()
    for arch in ARCHES:
        native = set()
        for replica in (("first", "repeat") if repeat else ("first",)):
            host, shared, local = read_receipt(outputs, arch, replica)
            if host in hosts:
                raise ValueError(f"reused runner for {arch} {replica}")
            hosts.add(host)
            portable.add(shared)
            native.add(local)
        if len(native) != 1:
            raise ValueError(f"non-repeatable {arch} build")
    if len(portable) != 1:
        raise ValueError("portable evidence differs across builds")
    return f"{len(hosts)} independent native jobs agree: {portable.pop()} (diagnostic only)"


def log_download(name, row):
    check_digest(row["settings"])
    check_digest(row["normalized"])
    print(json.dumps({
        "job": name,
        "settingsSha256": row["settings"],
        "normalized": row["normalized"],
        "estimates": row["estimates"],
        "warningCodes": [warning["code"] for warning in row["warnings"]],
        "outputBytes": [output["bytes"] for output in row["raw"]],
        "resources": row["resources"],
    }, allow_nan=False))


def record_orca(report, arch, *, diagnostics=False):
    portable = orca_diagnostics(report, arch) if diagnostics else orca(report, arch)
    fields = (*ORCA_LOG_FIELDS, "releaseDifferences" if diagnostics else "refusal")
    print(json.dumps({key: report[key] for key in fields}))
    for name, row in sorted(report["jobs"].items()):
        log_download(name, row)
    if diagnostics:
        print("wide elapsed ms", [row["elapsedMs"] for row in report["capacity"]["wide"]["runs"]])
    return portable, report["buildSha256"]


def record(engine, arch, replica):
    if arch not in ARCHES or replica not in ("first", "repeat"):
        raise ValueError("unexpected native job")
    if engine == "prusa-stock":
        portable, native = prusa(sys.stdin.read())
    elif engine in ("orca-reference", "orca-sdk-build"):
        portable, native = orca_build(sys.stdin.read(), engine == "orca-sdk-build")
    elif engine in ("orca-sdk", "orca-sdk-diagnostics"):
        portable, native = record_orca(json.load(sys.stdin), arch, diagnostics=engine == "orca-sdk-diagnostics")
    else:
        raise ValueError("unknown native experiment")
    if engine in ("prusa-stock", "orca-reference", "orca-sdk-build"):
        print(json.dumps({"buildOnly": True, "shared": portable, "native": native}))
    result = receipt(arch, replica, os.environ["RUNNER_NAME"], portable, native)
    with Path(os.environ["GITHUB_OUTPUT"]).open("a") as stream:
        print(f"{arch}_{replica}={result}", file=stream)


if __name__ == "__main__":
    if sys.argv[1:] == ["compare"]:
        print(compare(json.loads(os.environ["RECEIPTS"]), os.environ["GITHUB_EVENT_NAME"] == "workflow_dispatch"))
    elif len(sys.argv) == 5 and sys.argv[1] == "record":
        record(*sys.argv[2:])
    else:
        raise SystemExit("expected record ENGINE ARCH REPLICA or compare")
