"""Standalone packed SDK comparison. Keep the original AMD64 failures visible."""

import json
import sys
from pathlib import Path

from qualification.comparisons import gate, provenance

from . import artifacts, capacity, contraction_results, evidence
from . import portable_replay as portable, reference_check as reference

EXPANDED = {"outputBytes": 160 * 1024**2, "scratchBytes": 320 * 1024**2, "timeoutMs": 900_000}


def check_retry(name, group):
    first, retry = group["first"], group["repeat"]
    exact = {
        "outputBytes": first["result"]["output"]["bytes"],
        "scratchBytes": first["evidence"]["scratchBytes"],
        "timeoutMs": EXPANDED["timeoutMs"],
    }
    reference.check_fields(name, first, budget=EXPANDED)
    reference.check_fields(name, retry, budget=exact, estimates=first["estimates"])
    reference.check_fields(name, retry["evidence"], scratchBytes=exact["scratchBytes"])


def check_downloads(capture, jobs, resources):
    check_retry("wide", capture["expanded"])
    check_retry("nine", capture["large"])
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


def report(stage, arch):
    capture = json.loads(reference.bounded(stage / "capture.json", 16 * 1024**2))
    platform = f"linux/{arch}"
    reference.check_fields("full SDK", capture, platform=platform, closed=36)
    evidence.require(capture["large"] is not None, "missing nine-knurl exercise")
    pins = artifacts.reviewed("segmented")
    recipe = evidence.sdk_recipe(platform, "segmented", pins)
    jobs = evidence.sdk_downloads(capture, "segmented", pins)
    resources = capacity.measure(capture, jobs, "segmented")
    check_downloads(capture, jobs, resources)
    resources["native"] = {
        label: compare_driver(stage / label / "result", arch, label)
        for label in ("reference", "portable")
    }
    for label, driver in resources["native"].items():
        check_driver(driver, arch, label)
    return {
        "status": "blocked", "platform": platform, "variant": "segmented",
        "artifacts": pins, "buildSha256": provenance.identity(recipe),
        "clientSha256": capture["clientSha256"], "browser": capture["chromium"],
        "closed": capture["closed"], "peakBytes": capture["peak"],
        "jobs": jobs, "capacity": resources,
    }


if __name__ == "__main__":
    path, cpu = sys.argv[1:]
    print(json.dumps(report(Path(path), cpu), allow_nan=False))
