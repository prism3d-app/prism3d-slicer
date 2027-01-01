"""Select the frozen proof and native comparisons, then require their results."""

import json
import os
import re
import subprocess
import sys

# The verifier builds with engines/orca as its entire Docker context.
PROOF_PATHS = (
    "engines/orca",
    "tools/ci/verify-orca.sh",
    "tools/ci/tests/orca_build_inputs_test.py",
    "tools/ci/tests/orca_u1_inputs_test.py",
    "tools/ci/orca_gate.py",
    "tools/ci/tests/orca_gate_test.py",
    ".github/workflows",
    ".github/actions",
    ".gitattributes",
    "engines/.gitattributes",
)


SHARED = (
    "families/slic3r", ".gitattributes", "engines/.gitattributes", ".github/workflows",
    "tools/ci/orca_gate.py", "tools/ci/native-replay.sh", "tools/ci/native_engines.py",
    "tools/ci/kernel-inputs.sha256", "tools/ci/tests/orca_upstream_test.py",
)
ENGINE_INPUTS = {
    "orca-sdk": (
        "engines/orca", "engines/orca-adapter", "packages",
        "qualification/comparisons", "qualification/resources",
        "tools/ci/compare_orca_u1.py", "tools/ci/compare_orca_u1_candidate",
        "tools/ci/orca_cli",
        "tools/ci/build-sdk-consumer.sh", "tools/ci/build-orca-handoff.sh",
        "package.json", "bun.lock", "tsconfig.json",
    ),
    "prusa-stock": ("engines/prusaslicer",),
}


def changed(base: str, head: str, paths: tuple[str, ...]) -> bool:
    """Only an unambiguous diff can authorize a skip."""
    if not all(re.fullmatch("[0-9a-f]{40}", sha) for sha in (base, head)):
        return True
    try:
        shallow = subprocess.check_output(
            ["git", "rev-parse", "--is-shallow-repository"]
        )
        if shallow != b"false\n":
            return True
        # Criss-cross histories can have several equally good merge bases.
        (ancestor,) = subprocess.check_output(
            ["git", "merge-base", "--all", base, head],
            text=True,
            stderr=subprocess.PIPE,
        ).splitlines()
        # Let Git match both sides of moves as deletion + addition. No API
        # file limit, filename parsing or dependency on the checkout's HEAD.
        diff = ["git", "diff", "--quiet", "--no-renames", ancestor, head, "--"]
        result = subprocess.run([*diff, *paths], check=False)
        return result.returncode != 0
    except (OSError, subprocess.CalledProcessError, ValueError):
        print("Cannot establish a unique diff; running the check.", file=sys.stderr)
        return True


def select(event: str, base: str, head: str) -> str:
    return "run" if event != "pull_request" or changed(base, head, PROOF_PATHS) else "skip"


def engines(base: str, head: str) -> list[str]:
    return [
        name for name, paths in ENGINE_INPUTS.items()
        if changed(base, head, (*SHARED, *paths, ":(exclude)**/*.md"))
    ]


def native_result(outputs: dict) -> str:
    """Only the ordered subset emitted by the selector can authorize a skip."""
    try:
        selected = json.loads(outputs.get("engines", ""))
    except (TypeError, ValueError):
        raise SystemExit("Missing native selection") from None
    if not isinstance(selected, list) or selected != [key for key in ENGINE_INPUTS if key in selected]:
        raise SystemExit("Invalid native selection")
    return "success" if selected else "skipped"


def verify(event: str, needs: dict) -> None:
    """Allow only selected skips, never a missing result."""
    outputs = needs.get("plan", {}).get("outputs", {})
    proof = outputs.get("proof")
    if proof != "run" and not (event == "pull_request" and proof == "skip"):
        raise SystemExit("Missing or invalid frozen proof selection")
    expected = {
        "plan": "success",
        "sdk": "success",
        "adapter": "success",
        "semgrep": "success",
        "attribution": "skipped" if event == "push" else "success",
        "orca": "skipped" if proof == "skip" else "success",
        "native": native_result(outputs),
    }
    results = {job: data.get("result") for job, data in needs.items()}
    if results != expected:
        raise SystemExit(f"Expected {expected}, got {results}")


if __name__ == "__main__":
    event = os.environ["GITHUB_EVENT_NAME"]
    if sys.argv[1:] == ["select"]:
        base, head = os.getenv("BASE_SHA", ""), os.getenv("HEAD_SHA", "")
        print(f"proof={select(event, base, head)}")
        print(f"engines={json.dumps(engines(base, head))}")
    elif sys.argv[1:] == ["verify"]:
        verify(event, json.loads(os.environ["NEEDS"]))
    else:
        raise SystemExit("Usage: orca_gate.py select|verify")
