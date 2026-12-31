"""Compare fresh native diagnostic runs at one checkout. Never qualify a build."""

import json
import os
import sys
from importlib import import_module
from pathlib import Path

from qualification.comparisons.gate import check_digest, sha
from qualification.comparisons.provenance import UPSTREAM, files, identity

ARCHES = ("amd64", "arm64")
PRUSA_NATIVE = ("prusa-check", "build.sha256", "toolchain.tsv", "config-reference", "stock-reference")
PRUSA_WASM = ("plan-compiler.wasm", "config.wasm", "plan-singleton.wasm", "plan-stock.wasm")
ORCA_JOBS = {"original", "moved", "south", "west", "pair", "second", "fine"}


def prusa(report):
    """Only accept the final ordered lock proposal, never incidental build logs."""
    rows = [line.split("  ", 1) for line in report.splitlines()]
    if tuple(name for _, name in rows) != PRUSA_NATIVE + PRUSA_WASM:
        raise ValueError("incomplete Prusa stock build")
    for digest, _ in rows:
        check_digest(digest)
    measured = {name: digest for digest, name in rows}
    return (
        {name: measured[name] for name in PRUSA_WASM},
        {name: measured[name] for name in PRUSA_NATIVE},
    )


def reference(report, arch):
    """Only the pair/nine source inputs are shared. The ELF is CPU-specific."""
    build = import_module("engines.orca-adapter.reference_build")
    digest = report[:64]
    check_digest(digest)
    if report != f"{digest}  {build.DRIVER}\n":
        raise ValueError("expected one native reference digest")
    if (arch == "arm64") != (digest == build.capacity.NATIVE):
        raise ValueError("wrong architecture for the ARM64 reference")
    common = files(build.HERE / "reference.patch", build.HERE / "reference.Dockerfile",
                   build.HERE / "targets.json", build.HERE / "catalog.py")
    return {"source": UPSTREAM, "inputs": common}, digest


def orca(report, arch, *, full=False, variant="segmented"):
    """Compare the pinned SDK downloads, not absolute times or timestamped bytes."""
    if (
        report["platform"] != f"linux/{arch}"
        or report["variant"] != variant
        or report["status"] != "blocked"
        or (report["capacity"]["native"] is not None) != full
    ):
        raise ValueError("wrong native Orca SDK replay")
    artifacts = import_module("engines.orca-adapter.artifacts")
    if report["artifacts"] != artifacts.reviewed(variant):
        raise ValueError("different Orca artifacts")
    if report["jobs"].keys() != ORCA_JOBS:
        raise ValueError("incomplete Orca matrix")
    check_digest(report["clientSha256"])
    jobs = {
        name: {key: row[key] for key in ("recipe", "settings", "normalized", "estimates", "warnings")}
        for name, row in report["jobs"].items()
    }
    wide = report["capacity"]["wide"]
    shared = {
        "artifacts": report["artifacts"],
        "client": report["clientSha256"],
        "browser": report["browser"],
        "jobs": jobs,
        "wide": {key: wide[key] for key in ("normalized", "estimates", "warnings")},
    }
    if full:
        resources = report["capacity"]
        nine = resources["nine"]
        shared["nine"] = {key: nine[key] for key in ("mesh", "layers", "normalized", "recipe", "estimates", "warnings")}
        shared["standard"] = resources["standard"]["failures"]
        shared["refusals"] = {name: row["failure"] for name, row in resources["refusals"].items()}
    return shared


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
    # Compare native settings using digests only. Timings are observations,
    # not part of the portable result shared by the matrix.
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


def full_measurements(report, arch, *, workload=False):
    replay = import_module("engines.orca-adapter.sdk_full")
    resources = report["capacity"]
    drivers = resources["native"]
    if set(drivers) != {"reference", "portable"} or report["closed"] != replay.WORKERS[report["variant"]]:
        raise ValueError("incomplete full SDK comparison")
    if workload:
        replay.envelope.check_receipt(resources)
    elif report["variant"] == "sections":
        replay.check_scratch_probe(resources["scratchProbe"])
    for label, driver in drivers.items():
        replay.check_driver(driver, arch, label)
        for plate in ("pair", "nine"):
            row = driver[plate]
            print(json.dumps({
                "driver": label, "executable": driver["executable"], "plate": plate,
                "matchesSdk": row["matchesSdk"], "normalized": row["normalized"], "bytes": row["bytes"],
            }))
    log_nine(resources)
    return {"build": report["buildSha256"], "drivers": drivers}


def log_nine(resources):
    nine = resources["nine"]
    observation = (
        {"envelope": resources["envelope"], "downloadMs": resources["downloadMs"]}
        if "envelope" in resources else {"deadline": resources["deadline"]}
    )
    print(json.dumps({
        "status": "blocked", "nine": nine["normalized"], "estimates": nine["estimates"],
        "outputBytes": [run["output"]["bytes"] for run in nine["runs"]],
        "elapsedMs": [run["elapsedMs"] for run in nine["runs"]],
        "scratchBytes": [run["scratch"] for run in nine["runs"]],
        "capacity": [run["capacity"] for run in nine["runs"]],
        "standard": resources["standard"]["failures"], **observation,
    }, allow_nan=False))
    for run in nine["runs"]:
        print("nine phases", json.dumps(run["memory"], allow_nan=False))


def record_orca(report, arch, full, variant="segmented", *, workload=False):
    portable = orca(report, arch, full=full, variant=variant)
    check_digest(report["buildSha256"])
    native = full_measurements(report, arch, workload=workload) if full else report["buildSha256"]
    if workload:
        portable["envelope"] = report["capacity"]["envelope"]
        portable["sections"] = report["capacity"]["sections"]
        portable["wide"]["recipe"] = report["capacity"]["wide"]["recipe"]
    fields = ("platform", "buildSha256", "clientSha256", "artifacts", "peakBytes", "closed")
    print(json.dumps({key: report[key] for key in fields}))
    for name, row in sorted(report["jobs"].items()):
        log_download(name, row)
    print("wide elapsed ms", [row["elapsedMs"] for row in report["capacity"]["wide"]["runs"]])
    return portable, native


def record_sections(reports, arch):
    if set(reports) != {"segmented", "sections"}:
        raise ValueError("expected both SDK variants")
    replay = import_module("engines.orca-adapter.sdk_full")
    replay.check_pair(reports["segmented"], reports["sections"])
    shared, local = {}, {}
    for variant in ("segmented", "sections"):
        print("SDK variant", variant)
        shared[variant], local[variant] = record_orca(reports[variant], arch, True, variant)
        shared[variant]["wide"]["recipe"] = reports[variant]["capacity"]["wide"]["recipe"]
    if local["segmented"]["drivers"] != local["sections"]["drivers"]:
        raise ValueError("different native controls")
    shared["sections"]["sections"] = reports["sections"]["capacity"]["sections"]
    shared["sections"]["scratchRefusal"] = reports["sections"]["capacity"]["scratchProbe"]["failure"]
    print("section work", json.dumps(shared["sections"]["sections"]))
    return shared, local


def record(engine, arch, replica):
    if arch not in ARCHES or replica not in ("first", "repeat"):
        raise ValueError("unexpected native job")
    if engine == "prusa-stock":
        portable, native = prusa(sys.stdin.read())
        print(json.dumps({"wasm": portable, "native": native}))
    elif engine == "orca-reference":
        portable, native = reference(sys.stdin.read(), arch)
        print(json.dumps({"platform": arch, "referenceSha256": native, "buildOnly": True}))
    elif engine in ("orca-sdk", "orca-sdk-full"):
        portable, native = record_orca(json.load(sys.stdin), arch, engine == "orca-sdk-full")
    elif engine == "orca-sdk-sections":
        portable, native = record_sections(json.load(sys.stdin), arch)
    elif engine == "orca-sdk-envelope":
        portable, native = record_orca(json.load(sys.stdin), arch, True, "sections", workload=True)
    else:
        raise ValueError("unknown native experiment")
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
