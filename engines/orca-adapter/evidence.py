"""Evaluate the real SDK worker. Reproducing a no-go does not authorize use."""

import json
import subprocess
import sys
from pathlib import Path

from qualification.comparisons import gate, provenance, u1
from tools.ci.orca_cli.candidate import report

HERE = Path("engines/orca-adapter")
OUT = Path("target/orca-adapter")
# These extra rows are repeatability locks, not independent references.
CONTROLS = {
    "pair": "beeb61d457dc431124aa26a17d74aaad9bfb3c10e597c025ca17c70c3b61e1b8",
    "second": "7b162e52a3a2ccae73eee6f6e8b92ab60aea1786cb8330fab25947630b5c6432",
    "fine": "92c1d22d588329be371f729a18b8a51fbbc18dfbfcab0dbdcaf07d2fa342daeb",
}


def require(test, reason):
    if not test:
        raise ValueError(reason)


def verify_build(capture):
    pins = provenance.pins(HERE / "artifacts.sha256")
    for name, digest in pins.items():
        require(gate.sha((OUT / name).read_bytes()) == digest, f"changed {name}")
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
    catalog = json.loads((OUT / "catalog.json").read_bytes())
    # Additional leaves change the projected indexes. The three U1
    # inheritance chains and machine descriptor must be byte-identical.
    for name, digest in provenance.pins(provenance.ENGINE / "u1.sha256").items():
        if "/" in name:
            require(catalog["inputs"][name] == digest, f"changed U1 input {name}")
    return catalog


def check_job(row, target, pins):
    result = row["result"]
    output = row["gcode"].encode()
    require(
        result["output"] == {"sha256": gate.sha(output), "bytes": len(output)},
        "wrong SDK artifact",
    )
    selected = result["recipe"]["selection"]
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
    return report.u1.digest(report.normalized(row["gcode"]))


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
            "warnings": [e for e in row["events"] if e["op"] == "warning"],
            "capacity": row["evidence"]["capacity"],
            "scratch": row["evidence"]["scratchBytes"],
        }
    return results


def observed(case, row):
    require(row["placed"] == case.subject.fixture_sha256, "wrong placed mesh")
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


def matrix(root, capture):
    manifest = provenance.recipe()
    recipe = {
        "upstream": manifest,
        "artifacts": provenance.pins(HERE / "artifacts.sha256"),
        "binding": provenance.files(
            *(
                HERE / name
                for name in (
                    "catalog.py",
                    "targets.json",
                    "Dockerfile.append",
                    "plate.cmake",
                    "session.patch",
                    "binding.hpp",
                    "module.cpp",
                    "port.ts",
                    "selection.ts",
                    "test.worker.ts",
                )
            )
        ),
    }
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
    return {
        **gate.assess(required, comparisons, resources=None),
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


def main(path, app=None):
    capture = json.loads(Path(path).read_bytes())
    catalog = verify_build(capture)
    result = {
        "status": "blocked",
        "browser": capture["chromium"],
        "closed": capture["closed"],
        "peakBytes": capture["peak"],
        "refusals": capture["refusals"],
        "noGo": [
            "U1 processor warning 1000C001 is not in the release receipt",
            "no independent pair, fine or A250 reference here",
            "admission and recovery controls do not constitute a resource suite",
        ],
        "jobs": summarize(capture, catalog),
        "u1": matrix(acquire(app), capture) if app else "native comparison not run",
    }
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main(*sys.argv[1:])
