"""Evaluate the real SDK worker. Reproducing a no-go does not authorize use."""

import json
import math
import subprocess
import sys
from pathlib import Path

from qualification.comparisons import gate, provenance, u1
from tools.ci.orca_cli.candidate import report

from . import amd64, artifacts, capacity, diagnostics

HERE = Path("engines/orca-adapter")
OUT = Path("target/orca-adapter")
CLIENT = Path("target/sdk-browser/orca/consumer.js")
# Repeatability locks. The short replay does not compare pair to native.
CONTROLS = {
    "pair": "5bf06865ee93cc482fc763ebabe17285c7017ab6325d8635bff0851cc447dd12",
    "second": "7b162e52a3a2ccae73eee6f6e8b92ab60aea1786cb8330fab25947630b5c6432",
    "fine": "92c1d22d588329be371f729a18b8a51fbbc18dfbfcab0dbdcaf07d2fa342daeb",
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
    # Additional leaves change the projected indexes. The three U1
    # inheritance chains and machine descriptor must be byte-identical.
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
    expected = {**report.RELEASE, **CONTROLS}
    require(
        capture["results"].keys() == capture["repeat"].keys() == expected.keys(),
        "incomplete exercise",
    )
    results = {}
    for name, row in capture["results"].items():
        other = capture["repeat"][name]
        target = catalog["targets"][{"pair": 1, "second": 2}.get(name, 0)]
        normalized = check_job(row, target, capture["pins"])
        require(normalized == expected[name], f"unexpected {name} export")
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


def observed(case, row):
    require(row["placed"] == [case.subject.fixture_sha256], "wrong placed mesh")
    warnings = tuple(e["code"] for e in row["events"] if e["op"] == "warning")
    return gate.Capture(
        case.subject,
        case.browser,
        row["gcode"].encode(),
        row["evidence"]["settings"].encode(),
        warnings,
    )


def references(root, name, cases):
    source = root / ("contracted" if name in u1.FROZEN else "matrix/both") / name
    core = cases["core"]
    require(
        gate.sha(source.with_suffix(".stl").read_bytes())
        == core.subject.fixture_sha256,
        "native mesh drift",
    )
    cli = json.loads((root / f"{name}.cli.json").read_bytes())
    report.verified_release(name, cli)
    return {
        "core": gate.Capture(
            core.subject,
            core.native,
            source.with_suffix(".gcode").read_bytes(),
            source.with_suffix(".json").read_bytes(),
            (),
        ),
        "release": gate.Capture(
            core.subject,
            cases["release"].native,
            cli["gcode"].encode(),
            cli["settings"].encode(),
            (),
        ),
    }


def build_inputs(manifest, variant, pins):
    tower = provenance.CLI / "tower"
    recipe = {
        "upstream": manifest,
        "artifacts": pins,
        "tower": provenance.files(
            tower / "fillet.patch", tower / "direction.patch", tower / "arm_trig.hpp"
        ),
        "memory": provenance.files(
            Path("qualification/resources/export/segments.patch"),
            Path("qualification/resources/export/capture.patch"),
            Path("qualification/resources/probe/postprocess.patch"),
            Path("qualification/resources/probe/worker.mjs"),
            Path("families/slic3r/bounded_output.hpp"),
        ),
        "binding": provenance.files(
            *(
                HERE / name
                for name in (
                    "catalog.py",
                    "targets.json",
                    "Dockerfile.append",
                    "plate.cmake",
                    "session.patch",
                    "reserve.patch",
                    "reference.patch",
                    "reference.Dockerfile",
                    "build.sh",
                    "binding.hpp",
                    "module.cpp",
                    "port.ts",
                    "selection.ts",
                    "test.worker.ts",
                )
            )
        ),
    }
    if variant in ("compact", "extent", "sections"):
        recipe["compact"] = provenance.files(
            HERE / "compact.Dockerfile",
            HERE / "compact.py",
            HERE / "artifacts.sha256",
            Path("qualification/resources/history/history.patch"),
        )
    if variant in ("extent", "sections"):
        recipe["extent"] = provenance.files(
            HERE / "compact.sha256", HERE / "extent-build.sh", HERE / "extent.ts"
        )
    if variant == "sections":
        recipe["sections"] = provenance.files(
            HERE / "extent.sha256",
            HERE / "sections.ts",
            HERE / "sections/Dockerfile",
            HERE / "sections/cache.hpp",
            HERE / "sections/sections.patch",
        )
    return recipe


def matrix(root, capture, resources, recipe):
    manifest = recipe["upstream"]
    worker = gate.Build(
        provenance.DRIVER + " / arm64 / orca-plate-serial",
        capture["pins"]["wasm"],
        provenance.identity(recipe),
    )
    required, comparisons = {}, {}
    for name in report.RELEASE:
        cases = u1.cases(root, manifest, name, worker, geometry=True)
        native = references(root, name, cases)
        for kind, case in cases.items():
            key = f"{name}/{kind}"
            required[key] = case
            first, repeat = (
                observed(case, capture[slot][name]) for slot in ("results", "repeat")
            )
            row = u1.comparison(case, native[kind], first, repeat, name)
            require(
                row["reasons"]
                == [
                    "browser: warning or missing warning evidence",
                    "repeat: warning or missing warning evidence",
                ],
                f"{key}: unexpected comparison",
            )
            comparisons[key] = row
    # The extended test has a larger deadline and heap; it is evidence of
    # a failed qualification, not permission to substitute those limits.
    measured = None
    if resources["native"] is not None:
        measured = gate.Resources(
            worker,
            frozenset(c.subject for c in required.values()),
            provenance.identity(resources),
            passed=False,
        )
    return {
        **gate.assess(required, comparisons, resources=measured),
        "inputs": recipe,
        "comparisons": comparisons,
    }


def acquire(app):
    # Preserve the pre-existing, separately admitted source and release paths.
    run = subprocess.run(
        ["sh", "tools/ci/orca_cli/run.sh", str(app), "--channel"],
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    if run.returncode:
        raise RuntimeError(run.stdout[-2000:])
    (root,) = [
        Path(line.removeprefix("Local evidence: "))
        for line in run.stdout.splitlines()
        if line.startswith("Local evidence: ")
    ]
    print("Local reference captures:", root, file=sys.stderr)
    return root


def replay_inputs(capture, platform, variant, app, pins):
    require(capture["platform"] == platform, "wrong Playwright platform")
    if platform == "linux/arm64":
        # Short ARM64 and historical release comparisons use the frozen file.
        return build_inputs(provenance.recipe(), variant, pins)
    if platform == "linux/amd64":
        require(
            variant == "segmented" and app is None and capture["large"] is None,
            "AMD64 supports only the short SDK replay",
        )
    return sdk_recipe(platform, variant, pins)


def sdk_recipe(platform, variant, pins):
    # Both full replays and the short AMD64 replay stage a guarded compiler.
    require(platform in amd64.IMAGES, "unknown plate platform")
    manifest = {
        "arm64Baseline": provenance.recipe(),
        "platform": platform,
        "emsdk": "emscripten/emsdk@sha256:" + amd64.IMAGES[platform],
        "staging": provenance.files(HERE / "amd64.py"),
    }
    return build_inputs(manifest, variant, pins)


def sdk_downloads(capture, variant, pins):
    out = OUT if variant == "segmented" else Path(f"target/orca-{variant}")
    catalog = verify_build(capture, pins, out)
    jobs = summarize(capture, catalog)
    for group in (capture["expanded"], capture["large"]):
        if group is not None:
            for key in ("first", "repeat"):
                check_selection(group[key], catalog["targets"][0], capture["pins"])
    return jobs


def main(variant, path, platform, app=None):
    if variant == "sections":
        require(app, "sections requires the release comparison")
    capture = json.loads(Path(path).read_bytes())
    pins = artifacts.reviewed(variant)
    recipe = replay_inputs(capture, platform, variant, app, pins)
    jobs = sdk_downloads(capture, variant, pins)
    resources = capacity.evaluate(capture, jobs, OUT / "reference", variant)
    result = {
        "status": "blocked",
        "platform": platform,
        "variant": variant,
        "artifacts": pins,
        "clientSha256": capture["clientSha256"],
        "buildSha256": provenance.identity(recipe),
        "browser": capture["chromium"],
        "closed": capture["closed"],
        "peakBytes": capture["peak"],
        "refusals": capture["refusals"],
        "noGo": [
            "U1 processor warning 1000C001 is not in the release receipt",
            "no release parity claim for the pair, knurls, fine or A250",
            "the extended run requires a diagnostic memory budget and deadline",
        ],
        "jobs": jobs,
        "capacity": resources,
        "u1": matrix(acquire(app), capture, resources, recipe)
        if app
        else "native comparison not run",
    }
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main(*sys.argv[1:])
