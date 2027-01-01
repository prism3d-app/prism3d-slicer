"""Verify the SDK smoke or inspect the separate blocked Orca diagnostics."""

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
BOX = "6492ede3e3540b7cbcb50d44c4c332e7249fdb2dd914b11ed0361eb61c433cd3"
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
    return json.loads((out / "catalog.json").read_bytes())


def check_u1_inputs(catalog):
    for name, digest in provenance.pins(provenance.ENGINE / "u1.sha256").items():
        if "/" in name:
            require(catalog["inputs"][name] == digest, f"changed U1 input {name}")


def preset_identity(preset):
    return {key: preset[key] for key in ("id", "sha256")}


def check_profiles(profiles, target, pins):
    require(profiles["catalogSha256"] == pins["catalog"], "wrong catalog")
    for kind in ("machine", "process"):
        require(profiles[kind] == preset_identity(target[kind]), f"wrong {kind} profile chain")
    require(
        profiles["filaments"] == [preset_identity(preset) for preset in target["filaments"]],
        "wrong filament profile chains",
    )


def check_selection(row, target, pins):
    selected = row["result"]["recipe"]["selection"]
    require(selected["distribution"]["commit"] == provenance.UPSTREAM, "wrong revision")
    require(selected["build"]["artifactSha256"] == pins["wasm"], "wrong worker")
    require(selected["build"]["adapterSha256"] == pins["worker"], "wrong adapter")
    profiles = selected["profiles"]
    check_profiles(profiles, target, pins)
    config = json.loads(row["evidence"]["settings"])
    require(
        config["printer_model"] == selected["target"]["printer"] == target["printer"],
        "wrong model",
    )
    require(selected["target"]["nozzleMicrons"] == target["nozzleMicrons"], "wrong nozzle")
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


def smoke_download(row, target, pins, budget):
    """Check the actual file, not a historical digest or printer parity."""
    require(row["placed"] == [BOX], "wrong smoke plate")
    require(row["budget"] == budget, "wrong smoke download budget")
    require("failure" not in row, "smoke download failed")
    require(row["result"]["output"]["bytes"] <= budget["outputBytes"], "oversized smoke download")
    require(row["evidence"]["postBytes"] == row["result"]["output"]["bytes"], "incomplete smoke export")
    normalized = check_job(row, target, pins)
    lines = row["gcode"].split("\n")
    report.u1.effective_config(lines)
    require(lines.count("; EXECUTABLE_BLOCK_END") == 1, "missing or repeated end of print")
    require(lines.index("; EXECUTABLE_BLOCK_END") < lines.index("; CONFIG_BLOCK_START"),
            "wrong executable block order")
    # Orca writes the statistics after the config block. Do not accept a
    # prefix that happens to include the complete configuration.
    footer = lines[lines.index("; CONFIG_BLOCK_END") + 1:]
    require(any(line.startswith("; total layers count = ") for line in footer), "missing smoke export footer")
    return normalized


def smoke_refusal(row, output_size):
    require(row["budget"] == {**capacity.STANDARD, "outputBytes": output_size - 1}, "wrong short budget")
    require(row.get("failure") == "limit" and row.get("loaded") is True, "missing real output refusal")
    require(not {"result", "output", "gcode"} & row.keys(), "partial smoke download")
    observed = row["evidence"]
    require(observed["refusedOutput"] == output_size and not observed["refusedGrowth"], "wrong refusal channel")
    return {"failure": "limit", "refusedOutput": output_size}


def smoke(capture, catalog):
    require(capture["closed"] == 3, "incomplete smoke worker lifecycle")
    first, retry = capture["first"], capture["retry"]
    target = catalog["targets"][3]
    require(target["printer"] == "Generic Marlin Printer", "wrong generic smoke target")
    pins = capture["pins"]
    normalized = smoke_download(first, target, pins, capacity.STANDARD)
    size = first["result"]["output"]["bytes"]
    refusal = smoke_refusal(capture["refused"], size)
    require(normalized == smoke_download(retry, target, pins, {**capacity.STANDARD, "outputBytes": size}),
            "changed smoke output on retry")
    require(retry["result"]["recipe"] == first["result"]["recipe"], "changed recipe on retry")
    require(retry["evidence"]["settings"] == first["evidence"]["settings"], "changed settings on retry")
    require(retry["estimates"] == first["estimates"], "changed estimates on retry")
    warnings = [event for event in first["events"] if event["op"] == "warning"]
    require(warnings == [event for event in retry["events"] if event["op"] == "warning"],
            "changed warnings on retry")
    job = {
        "recipe": first["result"]["recipe"], "normalized": normalized,
        "settings": gate.sha(first["evidence"]["settings"].encode()), "estimates": first["estimates"],
        "warnings": warnings,
        "raw": [run["result"]["output"] for run in (first, retry)],
        "resources": {"first": resources(first), "retry": resources(retry)},
    }
    return {"status": "smoke-pass", "jobs": {"generic": job}, "refusal": refusal}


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


def diagnostic_matrix(capture, catalog):
    require(capture["closed"] == 33, "incomplete worker lifecycle")
    check_u1_inputs(catalog)
    jobs = summarize(capture, catalog)
    for key in ("first", "repeat"):
        check_selection(capture["expanded"][key], catalog["targets"][0], capture["pins"])
    return {
        "status": "blocked",
        "jobs": jobs, "capacity": capacity.evaluate(capture, jobs),
        "releaseDifferences": [key for key, digest in report.RELEASE.items() if jobs[key]["normalized"] != digest],
    }


def check_historical_drift(result):
    # Neither repeatability nor a new build identity excuses a changed
    # export. Surface discrepancies for upstream review, never repin here.
    outputs = {**result["jobs"], "wide": result["capacity"]["wide"]}
    drift = [name for name, digest in HISTORICAL.items() if outputs[name]["normalized"] != digest]
    if result["releaseDifferences"] or drift:
        raise ValueError(f"blocked exports: release={result['releaseDifferences']}, historical={drift}")


def main(path, platform, suite):
    capture = json.loads(Path(path).read_bytes())
    require(capture["platform"] == platform, "wrong Playwright platform")
    require(capture["suite"] == suite, "wrong Orca test suite")
    pins = artifacts.reviewed()
    catalog = verify_build(capture, pins, OUT)
    check = {"smoke": smoke, "diagnostics": diagnostic_matrix}[suite]
    result = {
        "platform": platform, "variant": "upstream",
        "artifacts": pins, "clientSha256": capture["clientSha256"],
        "buildSha256": provenance.identity(recipe(platform, pins)),
        "browser": capture["chromium"], "closed": capture["closed"], "peakBytes": capture["peak"],
        **check(capture, catalog),
    }
    print(json.dumps(result, allow_nan=False))
    if suite == "diagnostics":
        check_historical_drift(result)


if __name__ == "__main__":
    main(*sys.argv[1:])
