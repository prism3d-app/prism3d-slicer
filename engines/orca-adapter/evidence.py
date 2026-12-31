"""Verify the SDK exercise; report upstream release differences without tuning the kernel."""

import json
import math
import sys
from pathlib import Path

from qualification.comparisons import gate, provenance
from tools.ci.orca_cli.candidate import report

from . import amd64, artifacts, capacity, diagnostics, kernel, upstream

HERE = upstream.HERE
OUT = Path("target/orca-adapter")
CLIENT = Path("target/sdk-browser/orca/consumer.js")
# Historical repeatability controls, not independent native references.
HISTORICAL = {
    "pair": "5bf06865ee93cc482fc763ebabe17285c7017ab6325d8635bff0851cc447dd12",
    "second": "7b162e52a3a2ccae73eee6f6e8b92ab60aea1786cb8330fab25947630b5c6432",
    "fine": "92c1d22d588329be371f729a18b8a51fbbc18dfbfcab0dbdcaf07d2fa342daeb",
    "wide": "aaf9f1c8242b74b508fd31698140fdd84bcdd3f87c673b5414edf874422307d8",
}


def require(test, reason):
    if not test:
        raise ValueError(reason)


def verify_build(capture, pins, out):
    require(capture["clientSha256"] == gate.sha(CLIENT.read_bytes()), "wrong packed SDK consumer")
    for name, digest in pins.items():
        require(gate.sha((out / name).read_bytes()) == digest, f"changed {name}")
    require(
        capture["pins"]
        == {
            "wasm": pins["plate.wasm"],
            "catalog": pins["catalog.json"],
            "worker": pins["test.worker.js"],
        },
        "wrong comparison artifacts",
    )
    require("Chromium " + capture["chromium"] == provenance.DRIVER, "wrong browser")
    catalog = json.loads((out / "catalog.json").read_bytes())
    for name, digest in provenance.pins(provenance.ENGINE / "u1.sha256").items():
        if "/" in name:
            require(catalog["inputs"][name] == digest, f"changed U1 input {name}")
    return catalog


def check_selection(row, target, pins):
    selected = row["result"]["recipe"]["selection"]
    require(selected["distribution"]["commit"] == provenance.UPSTREAM, "wrong revision")
    require(selected["build"]["artifactSha256"] == pins["wasm"], "wrong worker")
    require(selected["build"]["adapterSha256"] == pins["worker"], "wrong adapter")
    profiles = selected["profiles"]
    require(profiles["catalogSha256"] == pins["catalog"], "wrong catalog")
    config = json.loads(row["evidence"]["settings"])
    require(
        config["printer_model"] == selected["target"]["printer"] == target["printer"],
        "wrong model",
    )
    require(config["curr_bed_type"] == target["bed"], "wrong bed")
    require(config["printer_settings_id"] == profiles["machine"]["id"], "wrong machine")
    require(config["print_settings_id"] == profiles["process"]["id"], "wrong process")
    require(
        config["filament_settings_id"] == [f["id"] for f in profiles["filaments"]],
        "wrong materials",
    )


def check_job(row, target, pins):
    output = row["gcode"].encode()
    require(
        row["result"]["output"] == {"sha256": gate.sha(output), "bytes": len(output)},
        "wrong SDK artifact",
    )
    check_selection(row, target, pins)
    return report.u1.digest(report.normalized(row["gcode"]))


def resources(row):
    """Measure each SDK attempt independently of the printer time estimate."""
    timing = row.get("timing", {})
    progress, download = timing.get("firstProgressMs"), timing.get("downloadMs")
    require(
        all(type(ms) in (int, float) and math.isfinite(ms) for ms in (progress, download))
        and 0 <= progress <= download and download > 0,
        "invalid SDK download timing",
    )
    scratch = row["evidence"]["scratchBytes"]
    capacity_bytes = row["evidence"]["capacity"]
    require(
        type(scratch) is int and scratch >= row["result"]["output"]["bytes"]
        and type(capacity_bytes) is int and 0 < capacity_bytes <= 512 * 1024**2,
        "invalid SDK memory measurement",
    )
    return {
        "firstProgressMs": progress, "downloadMs": download,
        "scratchBytes": scratch, "capacity": capacity_bytes,
    }


def summarize(capture, catalog):
    expected = set(report.RELEASE) | {"pair", "second", "fine"}
    require(
        capture["results"].keys() == capture["repeat"].keys() == expected,
        "incomplete exercise",
    )
    results = {}
    for name, row in capture["results"].items():
        other = capture["repeat"][name]
        target = catalog["targets"][{"pair": 1, "second": 2}.get(name, 0)]
        normalized = check_job(row, target, capture["pins"])
        require(
            normalized == check_job(other, target, capture["pins"]),
            "non-repeatable commands",
        )
        require(
            row["evidence"]["settings"] == other["evidence"]["settings"],
            "settings drift",
        )
        results[name] = {
            "recipe": row["result"]["recipe"],
            "normalized": normalized,
            "raw": [run["result"]["output"] for run in (row, other)],
            "settings": gate.sha(row["evidence"]["settings"].encode()),
            "estimates": row["estimates"],
            **diagnostics.compare(name, row, other),
            "resources": {"first": resources(row), "repeat": resources(other)},
        }
    return results


def recipe(platform, pins):
    return {
        "upstream": provenance.UPSTREAM, "tree": kernel.TREE, "wasmCompatibility": kernel.WASM_COPY,
        "platform": platform, "emsdk": amd64.IMAGES[platform], "artifacts": pins,
        "inputs": provenance.files(
            provenance.ENGINE / "Dockerfile", provenance.ENGINE / "core.patch",
            provenance.ENGINE / "deps.patch", provenance.ENGINE / "u1.patch",
            provenance.ENGINE / "inputs.py", *sorted((provenance.ENGINE / "tbb").glob("*.h")),
            Path("qualification/resources/probe/worker.mjs"),
            *sorted(Path("families/slic3r").glob("*.hpp")),
            provenance.CLI / "candidate/initialize.patch", provenance.CLI / "candidate/project.hpp",
            *(HERE / name for name in (
                "upstream.py", "kernel.py", "amd64.py", "build.sh", "inputs.Dockerfile", "Dockerfile.append",
                "catalog.py", "targets.json", "resolved.patch", "session.patch", "plate.cmake",
                "binding.hpp", "final_output.hpp", "module.cpp", "port.ts", "selection.ts", "test.worker.ts",
            )),
        ),
    }


def main(path, platform):
    capture = json.loads(Path(path).read_bytes())
    require(capture["platform"] == platform, "wrong Playwright platform")
    require(capture["closed"] == 33, "incomplete worker lifecycle")
    pins = artifacts.reviewed()
    catalog = verify_build(capture, pins, OUT)
    jobs = summarize(capture, catalog)
    for key in ("first", "repeat"):
        check_selection(capture["expanded"][key], catalog["targets"][0], capture["pins"])
    result = {
        "status": "blocked", "platform": platform, "variant": "upstream",
        "artifacts": pins, "clientSha256": capture["clientSha256"],
        "buildSha256": provenance.identity(recipe(platform, pins)),
        "browser": capture["chromium"], "closed": capture["closed"], "peakBytes": capture["peak"],
        "jobs": jobs, "capacity": capacity.evaluate(capture, jobs),
        "releaseDifferences": [key for key, digest in report.RELEASE.items() if jobs[key]["normalized"] != digest],
    }
    print(json.dumps(result, allow_nan=False))
    # Neither repeatability nor a new build identity excuses a changed
    # export. Surface discrepancies for upstream review, never repin here.
    outputs = {**jobs, "wide": result["capacity"]["wide"]}
    drift = [name for name, digest in HISTORICAL.items() if outputs[name]["normalized"] != digest]
    if result["releaseDifferences"] or drift:
        raise ValueError(f"blocked exports: release={result['releaseDifferences']}, historical={drift}")


if __name__ == "__main__":
    main(*sys.argv[1:])
