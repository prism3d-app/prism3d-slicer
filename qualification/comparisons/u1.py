"""Compare independent captures and check the frozen proof's resource evidence."""

from functools import partial

from tools.ci.orca_cli import compare as settings

from . import gate, orca
from . import provenance as pins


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
    if len(rows) != 14:
        raise ValueError("expected two complete resource sessions")
    return {
        "stock": frozen_session(rows[:7], "browser"),
        "fine": frozen_session(rows[7:], "browser-fine"),
    }


if __name__ == "__main__":
    raise SystemExit("Modified-kernel replay retired. See qualification/comparisons/README.md.")
