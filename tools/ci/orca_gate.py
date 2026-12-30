"""Select the frozen build and check the complete set of Actions job results."""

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


def select(event: str, base: str, head: str) -> str:
    """Only an unambiguous PR diff can authorize a skip."""
    if event != "pull_request":
        return "run"
    if not all(re.fullmatch("[0-9a-f]{40}", sha) for sha in (base, head)):
        return "run"
    try:
        shallow = subprocess.check_output(
            ["git", "rev-parse", "--is-shallow-repository"]
        )
        if shallow != b"false\n":
            return "run"
        # Criss-cross histories can have several equally good merge bases.
        (ancestor,) = subprocess.check_output(
            ["git", "merge-base", "--all", base, head],
            text=True,
            stderr=subprocess.PIPE,
        ).splitlines()
        # Let Git match both sides of moves as deletion + addition. No API
        # file limit, filename parsing or dependency on the checkout's HEAD.
        diff = ["git", "diff", "--quiet", "--no-renames", ancestor, head, "--"]
        result = subprocess.run([*diff, *PROOF_PATHS], check=False)
        return "skip" if result.returncode == 0 else "run"
    except (OSError, subprocess.CalledProcessError, ValueError):
        print("Cannot establish a unique PR diff; running the proof.", file=sys.stderr)
        return "run"


def verify(event: str, needs: dict) -> None:
    """Allow only the two intentional skips, never a missing result."""
    proof = needs.get("plan", {}).get("outputs", {}).get("proof")
    if proof != "run" and not (event == "pull_request" and proof == "skip"):
        raise SystemExit("Missing or invalid frozen proof selection")
    expected = {
        "plan": "success",
        "sdk": "success",
        "adapter": "success",
        "semgrep": "success",
        "attribution": "skipped" if event == "push" else "success",
        "orca": "skipped" if proof == "skip" else "success",
    }
    results = {job: data.get("result") for job, data in needs.items()}
    if results != expected:
        raise SystemExit(f"Expected {expected}, got {results}")


if __name__ == "__main__":
    event = os.environ["GITHUB_EVENT_NAME"]
    if sys.argv[1:] == ["select"]:
        selection = select(event, os.getenv("BASE_SHA", ""), os.getenv("HEAD_SHA", ""))
        print(f"proof={selection}")
    elif sys.argv[1:] == ["verify"]:
        verify(event, json.loads(os.environ["NEEDS"]))
    else:
        raise SystemExit("Usage: orca_gate.py select|verify")
