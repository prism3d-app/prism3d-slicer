"""Compare the original, width-only and geometry-corrected Orca U1 workers."""

import argparse
import json
import subprocess
import sys
from functools import partial
from pathlib import Path

from engines.orca.native import verify
from tools.ci import compare_orca_u1 as stock
from tools.ci.orca_cli import compare as settings
from tools.ci.orca_cli.candidate import report

from . import gate, orca
from . import provenance as pins

FROZEN = {
    "original": "28f895935418317fd9f34be5cd9029ef6a8786840e60bf552adb517eb6c6ab03",
    "moved": "f93e3a0a0ee38a16322a4d7be29e7c0f964a3c34ee0862cabe8ff54f97cd1688",
}
WIDTH_CORE = {
    **report.RELEASE,
    "south": "d3a4e6c0be947974dfa6993fc6e11c06a222f431ef8437803a5a289204fd2290",
    "west": "3c4e8adcc5765e63a6d05a372185172025dedc32f9f54be3728892b2a72f4946",
}


def subject(root: Path, name: str) -> gate.Subject:
    if name in verify.MESHES:
        path = "native/" + name + ".stl"
        digest = verify.MESHES[name]
    else:
        path = "channel/" + name + ".stl"
        digest = pins.pins(pins.TRIAL / "controls.sha256")[path]
    for mesh in (root / path, root / "contracted" / f"{name}.stl"):
        verify.check(mesh.read_bytes(), digest, name)
    return gate.Subject(
        "OrcaSlicer",
        "2.5.5",
        pins.UPSTREAM,
        "Snapmaker U1",
        400,
        pins.PROFILES,
        digest,
        "gcode",
        orca.FEATURES,
    )


def browser(case: gate.Case, row: dict) -> gate.Capture:
    # Stock lacks both observation exports. Never invent an empty warning list.
    warnings = None
    if "warnings" in row:
        count = row["warnings"]
        if type(count) is not int or count < 0:
            raise ValueError("invalid worker warning count")
        warnings = () if count == 0 else (f"worker warnings: {count}",)
    if row["log"] != []:
        warnings = ("worker diagnostics",)
    return gate.Capture(
        case.subject,
        case.browser,
        row["gcode"].encode(),
        row["settings"].encode() if "settings" in row else None,
        warnings,
    )


def comparison(case, native, worker, repeat, name):
    result = gate.compare(case, native, worker, repeat, partial(orca.decode, name))
    result.update(orca.difference(native.output, worker.output))
    if not result["normalizedRepeatable"]:
        result["repeatDifference"] = orca.difference(worker.output, repeat.output)
    return result


def historical(root, manifest, name, workers):
    case = gate.Case(
        subject(root, name),
        pins.native(root, name, manifest, frozen=True),
        pins.worker(root, "stock", manifest),
        FROZEN[name],
        verify.SETTINGS,
        settings.LIMIT,
    )
    data = (root / "native" / f"{name}.gcode").read_bytes()
    resolved = (root / "native" / f"{name}.json").read_bytes()
    native = gate.Capture(case.subject, case.native, data, resolved, ())
    first, repeat = (browser(case, run["stock"][name]) for run in workers)
    result = comparison(case, native, first, repeat, name)
    release = settings.read(root / "u1.json", settings.CLI, "official CLI")
    delta = settings.compare(json.loads(resolved), release)
    result["cliSettings"] = {
        "sha256": settings.CLI,
        "equal": delta["equal"],
        "changed": sorted(delta["changed"]),
    }
    # Reproducing *a* refusal isn't enough: require the old command stream.
    for capture in (first, repeat):
        observed = stock.compare(
            stock.inspect(data), stock.inspect(capture.output), name
        )
        changed = [row["layer"] for row in observed["layers"] if row["xyz"]]
        if observed["wasm"]["commands"] != stock.BLOCKED_WASM[name] or changed != [
            1,
            2,
            3,
            11,
            12,
            13,
        ]:
            raise ValueError("historical refusal changed")
    if result["status"] != "blocked" or result["first"]["index"] != 107:
        raise ValueError("failed to reject the historical worker")
    return result


def cases(root, manifest, name, worker, geometry):
    scope = subject(root, name)
    if geometry and name not in verify.MESHES:
        # The --channel runner verifies the four ELFs before executing them.
        both = pins.pins(pins.CLI / "channel/native.sha256")["both"]
        native = gate.Build(
            "linux-arm64 / spacing and clipping", both, pins.identity(manifest)
        )
    else:
        native = pins.native(root, name, manifest, frozen=False)
    expected = report.RELEASE if geometry else WIDTH_CORE
    release = gate.Build(
        "linux-arm64 / release CLI", pins.RELEASE_ELF, pins.identity(manifest)
    )
    return {
        "core": gate.Case(
            scope, native, worker, expected[name], settings.CLI, settings.LIMIT
        ),
        "release": gate.Case(
            scope, release, worker, report.RELEASE[name], settings.CLI, settings.LIMIT
        ),
    }


def candidate(root, name, workers, required, geometry):
    core_case, release_case = required["core"], required["release"]
    folder = "matrix/both" if geometry and name not in verify.MESHES else "contracted"
    base = root / folder / name
    verify.check(
        base.with_suffix(".stl").read_bytes(), core_case.subject.fixture_sha256, name
    )
    core = gate.Capture(
        core_case.subject,
        core_case.native,
        base.with_suffix(".gcode").read_bytes(),
        base.with_suffix(".json").read_bytes(),
        (),
    )
    cli = json.loads((root / f"{name}.cli.json").read_bytes())
    report.verified_release(
        name, cli
    )  # checks the plate receipt and both warning channels
    independent = gate.Capture(
        release_case.subject,
        release_case.native,
        cli["gcode"].encode(),
        cli["settings"].encode(),
        (),
    )
    first, repeat = (
        browser(core_case, workers[slot][name]) for slot in ("candidate", "repeat")
    )
    return {
        "core": comparison(core_case, core, first, repeat, name),
        "release": comparison(release_case, independent, first, repeat, name),
    }


def check_environment(session: list[dict], target: str) -> None:
    ready, closed = session[0], session[-1]
    if any(
        (r["target"], r["suite"], r["browser"]) != (target, "frozen", "chromium")
        for r in session
    ):
        raise ValueError("wrong resource evidence")
    if (
        ready["event"],
        ready["architecture"],
        ready["chromium"],
        ready["deadlineMs"],
        closed["event"],
    ) != (
        "ready",
        "arm64",
        pins.DRIVER.split()[1],
        60000,
        "closed",
    ):
        raise ValueError("wrong browser or incomplete session")


def frozen_session(session: list[dict], target: str) -> dict:
    check_environment(session, target)
    ready, deadline, box, cancel, retry, short, _ = session
    if (
        deadline["elapsedMs"] < ready["deadlineMs"]
        or deadline["closedMs"] < ready["deadlineMs"]
    ):
        raise ValueError("interrupted before deadline")
    for job, expected in ((deadline, "deadline"), (cancel, "cancelled")):
        if (job["event"], job["outcome"], job["outputBytes"], job["retained"]) != (
            "nine",
            expected,
            0,
            True,
        ):
            raise ValueError("expected bounded interruption")
    for job, fixture in ((box, "box"), (retry, "box"), (short, "short")):
        if (job["event"], job["outcome"]) != (fixture, "returned") or not 0 < job[
            "outputBytes"
        ] <= settings.LIMIT:
            raise ValueError("missing recovery")
    return {"status": "blocked", "reason": "nine-knurl deadline", "events": session}


def frozen_limits(rows: list[dict]) -> dict:
    # The resource runner already asserts the memory samples, output caps,
    # retained geometry and recovery. Bind both complete sessions to this run.
    if len(rows) != 14:
        raise ValueError("expected two complete resource sessions")
    return {
        "stock": frozen_session(rows[:7], "browser"),
        "fine": frozen_session(rows[7:], "browser-fine"),
    }


def flatten(rows):
    return {
        f"{name}/{key}": value
        for name, row in rows.items()
        for key, value in row.items()
    }


def variant(root, manifest, variant_name, runs):
    worker = pins.worker(root, variant_name, manifest)
    geometry = variant_name == "geometry"
    required = {
        name: cases(root, manifest, name, worker, geometry) for name in report.RELEASE
    }
    rows = {
        name: candidate(root, name, runs, references, geometry)
        for name, references in required.items()
    }
    return {
        # Neither frozen worker's limits can stand in for a later worker.
        **gate.assess(flatten(required), flatten(rows), resources=None),
        "comparisons": rows,
    }


def matrix(root: Path, limits: list[dict]) -> dict:
    verify.verify(root / "native")
    manifest = pins.recipe()
    runs = [
        json.loads((root / file).read_bytes()) for file in ("worker.json", "fused.json")
    ]
    frozen = {name: historical(root, manifest, name, runs) for name in FROZEN}
    geometry = json.loads((root / "geometry.json").read_bytes())
    return {
        **variant(root, manifest, "geometry", geometry),
        "manifest": manifest,
        "historical": frozen,
        "historicalResources": frozen_limits(limits),
        "widthControl": variant(root, manifest, "fused", runs[1]),
    }


def run(app: Path) -> dict:
    # Only consume captures from this invocation. Do not select the newest
    # directory in target/: another experiment may be running concurrently.
    proof = subprocess.run(
        ["sh", "tools/ci/orca_cli/run.sh", str(app), "--channel"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        check=True,
    )
    lines = proof.stdout.splitlines()
    if [line for line in lines if line.startswith("Chromium ")] != [pins.DRIVER] * 3:
        raise ValueError("unreviewed browser")
    (root,) = [
        Path(line.removeprefix("Local evidence: "))
        for line in lines
        if line.startswith("Local evidence: ")
    ]
    print(f"Local evidence: {root}", file=sys.stderr)
    resources = subprocess.check_output(
        ["sh", "qualification/resources/run.sh"], text=True
    )
    return matrix(root, [json.loads(line) for line in resources.splitlines()])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path, help="local Prism3D Git checkout")
    args = parser.parse_args()
    try:
        result = run(args.app)
        print(json.dumps(result, allow_nan=False))
    except subprocess.CalledProcessError as error:
        if error.stdout:
            print(error.stdout[-2000:], file=sys.stderr)
        parser.error(str(error))
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        AttributeError,
    ) as error:
        parser.error(str(error))
    return int(result["status"] == "blocked")


if __name__ == "__main__":
    raise SystemExit(main())
