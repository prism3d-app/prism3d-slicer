"""Bound the upstream adapter's short and wide exports independently."""

from qualification.comparisons import gate

WIDE = "866c4e2c99cb3cff4da554b31315e0219438cae762993ced72e285e4030ee5db"
STANDARD = {"outputBytes": 512 * 1024, "scratchBytes": 8 * 1024**2, "timeoutMs": 60_000}


def check_plate(row, settings):
    if row["placed"] != [WIDE] or row["layers"] != 5 or not row["printEnd"]:
        raise ValueError("wrong or incomplete capacity plate")
    if gate.sha(row["evidence"]["settings"].encode()) != settings:
        raise ValueError("different capacity settings")
    if [e["code"] for e in row["events"] if e["op"] == "warning"] != ["orca.1000C001"]:
        raise ValueError("processor warning drift")


def measurement(row, settings):
    check_plate(row, settings)
    evidence = row["evidence"]
    output = row["result"]["output"]
    if evidence["postBytes"] != output["bytes"] or evidence["refusedGrowth"] or evidence["refusedOutput"]:
        raise ValueError("incomplete postprocessing")
    gate.check_digest(row["digest"])
    gate.check_digest(output["sha256"])
    return {
        "output": output, "capacity": evidence["capacity"], "scratch": evidence["scratchBytes"],
        "firstPass": evidence["firstPassBytes"], "elapsedMs": row["elapsedMs"],
    }


def check_boundaries(edges, control):
    # Both one-byte-short jobs must reach the same final block. A failure
    # while writing the first pass would not exercise either boundary.
    output, scratch = edges["output"], edges["scratch"]
    refused = scratch["refusedGrowth"]
    if refused <= 0 or output["refusedGrowth"] != 0:
        raise ValueError("wrong refusal channel")
    if output["refusedOutput"] != control["output"]["bytes"] or scratch["refusedOutput"]:
        raise ValueError("wrong output refusal")
    for row in (output, scratch):
        if row["firstPassBytes"] != control["firstPass"]:
            raise ValueError("partial first pass")
        if row["postBytes"] + refused != control["output"]["bytes"]:
            raise ValueError("wrong final block")
        if row["scratchBytes"] + refused != control["scratch"]:
            raise ValueError("wrong scratch boundary")
    return edges


def check_standard(name, row):
    expected = "timeout" if name == "nine" else "limit"
    if row["budget"] != STANDARD or row["failure"] != expected or not row["loaded"]:
        raise ValueError(f"wrong standard refusal: {name}")
    if name in ("nine-fine", "nine-scaled") and row["evidence"]["scratchBytes"]:
        raise ValueError(f"height refusal after scratch growth: {name}")
    return expected


def standard_limits(capture, wide):
    cases = {
        "wide": capture["expanded"]["standard"],
        "nine-fine": capture["refusals"]["nine-fine"],
        "nine-scaled": capture["refusals"]["nine-scaled"],
    }
    if capture.get("large") is not None:
        cases["nine"] = capture["large"]["standard"]
    check_wide(cases["wide"]["evidence"], wide)
    return {
        "budget": STANDARD,
        "failures": {name: check_standard(name, row) for name, row in cases.items()},
        "wide": cases["wide"]["evidence"],
    }


def check_wide(evidence, control):
    written = evidence["postBytes"]
    if not 0 < written <= STANDARD["outputBytes"] < control["output"]["bytes"]:
        raise ValueError("wrong standard output boundary")
    if evidence["refusedGrowth"] or evidence["scratchBytes"] > STANDARD["scratchBytes"]:
        raise ValueError("unexpected standard scratch refusal")
    if evidence["firstPassBytes"] != control["firstPass"]:
        raise ValueError("different standard first pass")
    overhead = control["scratch"] - control["output"]["bytes"]
    if evidence["scratchBytes"] - written != overhead:
        raise ValueError("unexpected standard scratch accounting")


def evaluate(capture, jobs):
    rows = capture["expanded"]
    first, repeat = rows["first"], rows["repeat"]
    if first["digest"] != repeat["digest"] or first["result"]["recipe"] != repeat["result"]["recipe"]:
        raise ValueError("non-repeatable plate")
    runs = [measurement(row, jobs["original"]["settings"]) for row in (first, repeat)]
    control = runs[0]
    if rows["standard"]["evidence"]["refusedOutput"] <= STANDARD["outputBytes"]:
        raise ValueError("missing output refusal")
    return {
        "status": "blocked", "native": None,
        "standard": standard_limits(capture, control),
        "oneByteShort": check_boundaries(rows["boundaries"], control),
        "wide": {
            "normalized": first["digest"], "estimates": first["estimates"],
            "warnings": ["orca.1000C001"], "runs": runs,
        },
    }
