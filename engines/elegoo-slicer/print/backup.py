"""Keep the three pinned model hooks; refuse the two active desktop calls."""

import hashlib
import resource
import signal
import subprocess
from pathlib import Path

ROOT = Path(__file__).parent
MANAGER = "_BBS_Backup_Manager::get()."
REFUSAL = "refuse_desktop_backup"


def section(source, start, stop, digest):
    first = f"\nvoid {start}\n"
    last = f"\nvoid {stop}\n"
    if source.count(first) != 1 or source.count(last) != 1:
        raise ValueError(f"ambiguous backup boundary: {start}")
    body = source[source.index(first) + 1 : source.index(last)]
    if hashlib.sha256(body.encode()).hexdigest() != digest:
        raise ValueError(f"changed backup implementation: {start}")
    return body


def isolate(body, call):
    line = f"    {MANAGER}{call};\n"
    if body.count(line) != 1:
        raise ValueError(f"expected one manager call: {call}")
    changed = body.replace(line, f"    {REFUSAL}();\n")
    # The vendor's delete body includes a commented-out manager call.
    if any("_BBS_Backup_Manager" in s.partition("//")[0] for s in changed.splitlines()):
        raise ValueError("unexpected manager reference")
    return changed


def extract(source):
    mesh = section(
        source,
        "save_object_mesh(ModelObject& object)",
        "backup_soon()",
        "17f2311a4bd7ba8970cab96a1cf9ac4e1b2763177ad3702113e6c406066c7810",
    )
    remove = section(
        source,
        "remove_backup(Model& model, bool removeAll)",
        "set_backup_interval(long interval)",
        "f47385d96b2040f309fdb4ce18f2079001325dce6ce4b9dfcdc2d4a205f84679",
    )
    return isolate(mesh, "add_object_mesh(object)") + isolate(
        remove, "remove_backup(model, removeAll)"
    )


def test_guards():
    """Only a separate executable with synthetic types. No candidate objects."""
    if resource.getrlimit(resource.RLIMIT_CORE) != (0, 0):
        raise ValueError("guard tests require core dumps disabled")
    subprocess.run(
        ["c++", "-std=c++17", "-Ibuild", ROOT / "guard_test.cpp", "-o", "guard_test"],
        check=True,
    )
    returns = ("detached", "disabled", "no-volumes", "no-instances", "delete")
    refusals = ("save", "remove", "remove-all")
    for case in returns + refusals:
        result = subprocess.run(["./guard_test", case], timeout=5, check=False)
        expected = 0 if case in returns else -signal.SIGABRT
        if result.returncode != expected:
            raise ValueError(f"{case}: expected {expected}, got {result.returncode}")
    print("Synthetic backup guards: 5 returns, 3 SIGABRT refusals")


def build_isolated():
    source = Path("/vendor/src/libslic3r/Format/bbs_3mf.cpp").read_text()
    Path("build/backup.inc").write_text(extract(source))
    test_guards()
    subprocess.run(
        ["cmake", "--build", "build", "-j1", "--target", "isolated"], check=True
    )
