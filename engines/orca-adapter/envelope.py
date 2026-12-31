"""A separate workload trial, never evidence for the standard watchdog."""

import math

from . import capacity

BUDGET = {"outputBytes": 144 * 1024**2, "scratchBytes": 288 * 1024**2, "timeoutMs": 120_000}
MEMORY = 3 * 1024**3


def check_time(ms):
    if type(ms) not in (int, float) or not math.isfinite(ms) or not 0 < ms <= BUDGET["timeoutMs"]:
        raise ValueError("outside workload deadline")


def check_refusal(row, expected, counts):
    if row["failure"] != "limit" or row["sdkReason"] != "engine" or row["loaded"] is not True:
        raise ValueError("not a worker limit")
    if any(key in row for key in ("result", "gcode", "output", "digest")):
        raise ValueError("file returned on refusal")
    if row["budget"] != expected:
        raise ValueError("wrong one-byte budget")
    check_time(row["elapsedMs"])
    evidence = row["evidence"]
    if capacity.read_section_counts(evidence) != counts:
        raise ValueError("section work changed on refusal")
    if not 0 < evidence["postBytes"] <= expected["outputBytes"]:
        raise ValueError("out-of-bounds partial export")
    if not 0 < evidence["scratchBytes"] <= expected["scratchBytes"]:
        raise ValueError("out-of-bounds scratch usage")
    return evidence


def check_large(group, control):
    if group["standard"] is not None:
        raise ValueError("standard attempt cannot replace workload trial")
    size, scratch = control["output"]["bytes"], control["scratch"]
    if not 0 < size <= BUDGET["outputBytes"] or not 0 < scratch <= BUDGET["scratchBytes"]:
        raise ValueError("workload byte limits exceeded")
    counts = capacity.read_section_counts(group["first"]["evidence"])
    exact = {**BUDGET, "outputBytes": size, "scratchBytes": scratch}
    edges = {}
    for name, key in (("output", "outputBytes"), ("scratch", "scratchBytes")):
        expected = {**exact, key: exact[key] - 1}
        edges[name] = check_refusal(group["boundaries"][name], expected, counts)
    capacity.check_boundaries(edges, control)
    return {
        "budget": BUDGET, "containerBytes": MEMORY, "outputBytes": size, "scratchBytes": scratch,
        "finalBlockBytes": edges["scratch"]["refusedGrowth"],
    }


def measure(capture, jobs):
    if capture["memoryLimit"] != MEMORY or not 0 < capture["peak"] <= MEMORY:
        raise ValueError("wrong workload container budget")
    result = capacity.measure_exports(capture, jobs, "sections")
    # Only wide and the two height refusals ran at the standard limits.
    result["standard"] = capacity.short_limits(capture, result["wide"]["runs"][0])
    result["envelope"] = check_large(capture["large"], result["nine"]["runs"][0])
    result["downloadMs"] = [capture["large"][key]["timing"]["downloadMs"] for key in ("first", "repeat")]
    check_receipt(result)
    return result


def check_budget(facts):
    if facts["budget"] != BUDGET or facts["containerBytes"] != MEMORY:
        raise ValueError("wrong workload budget")
    if not 0 < facts["finalBlockBytes"] <= facts["outputBytes"] <= BUDGET["outputBytes"]:
        raise ValueError("wrong workload output")
    if not 0 < facts["scratchBytes"] <= BUDGET["scratchBytes"]:
        raise ValueError("wrong workload scratch")


def check_receipt(resources):
    if "deadline" in resources or "scratchProbe" in resources or "nine" in resources["standard"]["failures"]:
        raise ValueError("mixed workload and watchdog evidence")
    facts = resources["envelope"]
    check_budget(facts)
    first, retry = resources["downloadMs"]
    check_time(first)
    check_time(retry)
    initial, repeat = resources["nine"]["runs"]
    for run in (initial, repeat):
        if run["output"]["bytes"] != facts["outputBytes"] or run["scratch"] != facts["scratchBytes"]:
            raise ValueError("inconsistent workload measurements")
