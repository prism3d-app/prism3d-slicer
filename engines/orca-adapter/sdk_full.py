"""Standalone packed SDK comparison. Keep the original AMD64 failures visible."""

import json
import sys
from pathlib import Path

from qualification.comparisons import gate, provenance

from . import artifacts, capacity, contraction_results, envelope, evidence
from . import portable_replay as portable, reference_check as reference

EXPANDED = {"outputBytes": 160 * 1024**2, "scratchBytes": 320 * 1024**2, "timeoutMs": 900_000}
# The paired section worker adds a scratch probe; the separate envelope
# instead runs two one-byte refusals in place of the standard timeout.
WORKERS = {"segmented": 36, "sections": 37}


def check_retry(name, group, budget=EXPANDED):
    first, retry = group["first"], group["repeat"]
    exact = {
        "outputBytes": first["result"]["output"]["bytes"],
        "scratchBytes": first["evidence"]["scratchBytes"],
        "timeoutMs": budget["timeoutMs"],
    }
    reference.check_fields(name, first, budget=budget)
    reference.check_fields(name, retry, budget=exact, estimates=first["estimates"])
    reference.check_fields(name, retry["evidence"], scratchBytes=exact["scratchBytes"])


def check_downloads(capture, jobs, resources, nine_budget=EXPANDED):
    check_retry("wide", capture["expanded"])
    check_retry("nine", capture["large"], nine_budget)
    # Both placements, both downloads. The large plate uses the single-slot
    # settings, not the two-tool settings. Neither native driver sets SDK pins.
    for name, (meshes, settings, size, digest) in reference.controls().items():
        if name == "pair":
            rows = [capture[group][name] for group in ("results", "repeat")]
            normalized = jobs[name]["normalized"]
        else:
            rows = [capture["large"][key] for key in ("first", "repeat")]
            normalized = resources[name]["normalized"]
        evidence.require(normalized == digest, f"unexpected SDK {name} digest")
        for row in rows:
            reference.check_fields(name, row, placed=list(meshes.values()))
            reference.check_fields(name, row["result"]["output"], bytes=size)
            evidence.require(capacity.warnings(row) == ["orca.1000C001"], f"wrong {name} warning")
            actual = gate.sha(row["evidence"]["settings"].encode())
            evidence.require(actual == settings, f"wrong {name} settings")


def compare_driver(root, arch, label):
    driver = {"reference": reference, "portable": portable}[label]
    result = {"executable": driver.checked_driver(root, arch)}
    for name, (meshes, settings, size, digest) in reference.controls().items():
        row = reference.observe_plate(root, name, meshes, settings)
        actual = row["bytes"], row["normalized"]
        result[name] = {**row, "matchesSdk": actual == (size, digest)}
    return result


def check_driver(result, arch, label):
    if label == "reference":
        executable = reference.reviewed(arch)
    else:
        executable = provenance.pins(portable.LOCKS[arch])[reference.build.DRIVER]
    reference.check_fields(label, result, executable=executable)
    for name, (meshes, settings, size, digest) in reference.controls().items():
        # Require the precise historical negative control, never use it as
        # another acceptable SDK output or change the strict reference gate.
        negative = label == "reference" and arch == "amd64"
        expected = contraction_results.AMD64[name] if negative else (size, digest)
        reference.check_fields(
            f"{arch} {label} {name}", result[name], bytes=expected[0], normalized=expected[1],
            settings=settings, settingsVerified=True, meshes=list(meshes.values()),
            warnings=["1000C001"], matchesSdk=not negative,
        )


def check_scratch_probe(probe):
    reference.check_fields(
        "isolated scratch", probe, failure="limit", firstPassScratchRefused=True,
        scratchLimit=capacity.STANDARD["scratchBytes"], outputLimit=capacity.STANDARD["outputBytes"],
        timeoutMs=EXPANDED["timeoutMs"], postBytes=0,
    )
    used = probe["scratchBytes"]
    evidence.require(
        0 < probe["firstPassBytes"] <= used <= probe["scratchLimit"] < used + probe["refusedGrowth"]
        and 85 <= probe["lastProgress"] < 100,
        "unproven first-pass scratch refusal",
    )


def browser_report(path, arch, variant, *, workload=False):
    capture = json.loads(reference.bounded(path, 16 * 1024**2))
    platform = f"linux/{arch}"
    reference.check_fields("full SDK", capture, platform=platform, closed=WORKERS[variant])
    evidence.require(capture["large"] is not None, "missing nine-knurl exercise")
    pins = artifacts.reviewed(variant)
    recipe = evidence.sdk_recipe(platform, variant, pins)
    jobs = evidence.sdk_downloads(capture, variant, pins)
    if workload:
        resources = envelope.measure(capture, jobs)
        check_downloads(capture, jobs, resources, envelope.BUDGET)
    else:
        resources = capacity.measure(capture, jobs, variant)
        check_downloads(capture, jobs, resources)
    if variant == "sections" and not workload:
        check_scratch_probe(capture["scratchProbe"])
        resources["scratchProbe"] = capture["scratchProbe"]
    return {
        "status": "blocked", "platform": platform, "variant": variant,
        "artifacts": pins, "buildSha256": provenance.identity(recipe),
        "clientSha256": capture["clientSha256"], "browser": capture["chromium"],
        "closed": capture["closed"], "peakBytes": capture["peak"],
        "jobs": jobs, "capacity": resources,
    }


def recipe_inputs(recipe, files):
    # Match selection.ts: contentDigest hashes the ordered browser pin object.
    pins = {"wasm": files["plate.wasm"], "catalog": files["catalog.json"],
            "worker": files["test.worker.js"]}
    selection = recipe["selection"]
    build = dict(selection["build"])
    for key, digest in (
        ("artifactSha256", pins["wasm"]), ("adapterSha256", pins["worker"]),
        ("manifestSha256", gate.sha(json.dumps(pins, separators=(",", ":")).encode())),
    ):
        evidence.require(build.pop(key) == digest, f"wrong recipe {key}")
    return {**recipe, "selection": {**selection, "build": build}}


def paired_inputs(result):
    resources = result["capacity"]
    rows = {**result["jobs"], "wide": resources["wide"], "nine": resources["nine"]}
    return {
        "client": result["clientSha256"], "browser": result["browser"],
        "refusals": {key: row["failure"] for key, row in resources["refusals"].items()},
        "standard": resources["standard"]["failures"],
        "plates": {
            name: (recipe_inputs(row["recipe"], result["artifacts"]), row.get("settings"),
                   row["normalized"], row["estimates"], row["warnings"])
            for name, row in rows.items()
        },
    }


def check_pair(baseline, candidate):
    evidence.require(paired_inputs(baseline) == paired_inputs(candidate), "section SDK result drift")
    for name, layers in (("wide", 5), ("nine", 700)):
        counts = candidate["capacity"]["sections"][name]
        generated = capacity.check_section_work(counts, layers)
        reference.check_fields(name, counts, generations=generated)


def report(stage, arch, mode=None):
    if mode not in (None, "--sections", "--envelope"):
        raise ValueError("unknown full SDK comparison")
    workload = mode == "--envelope"
    first = browser_report(stage / "capture.json", arch, "sections" if workload else "segmented", workload=workload)
    drivers = {}
    for label in ("reference", "portable"):
        driver = compare_driver(stage / label / "result", arch, label)
        check_driver(driver, arch, label)
        drivers[label] = driver
    first["capacity"]["native"] = drivers
    if mode != "--sections":
        return first
    candidate = browser_report(stage / "sections.json", arch, "sections")
    check_pair(first, candidate)
    candidate["capacity"]["native"] = drivers
    return {"segmented": first, "sections": candidate}


if __name__ == "__main__":
    path, *args = sys.argv[1:]
    print(json.dumps(report(Path(path), *args), allow_nan=False))
