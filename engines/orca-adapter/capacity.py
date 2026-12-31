"""Compare a downloaded SDK plate with the independent native driver."""

import hashlib

from engines.orca.native.verify import MESHES
from qualification.comparisons import gate, provenance
from tools.ci.orca_cli.candidate.report import normalized

NINE = "3786d02ed6092b6200472e7d1982a3b0c7518da3c318929d00d170f274ab6228"
NINE_OUTPUT = "f19ce52d6a3c85b154a6a376a02e0eb78fcac07dad2ea254dfe421e82412d3c9"
WIDE = "866c4e2c99cb3cff4da554b31315e0219438cae762993ced72e285e4030ee5db"
WIDE_OUTPUT = "aaf9f1c8242b74b508fd31698140fdd84bcdd3f87c673b5414edf874422307d8"
NATIVE = "e5e1ce950ab4af408482a17ace76d95644285a12157fecd76b6b8ed148ea84bd"
STANDARD = {"outputBytes": 512 * 1024, "scratchBytes": 8 * 1024**2, "timeoutMs": 60_000}


def native_digest(path):
    # The full plate has millions of lines. Only the timestamp in line
    # two can change. Do not split or decode the rest of the file.
    with path.open("rb") as stream:
        first, second = stream.readline(128), stream.readline(128)
        if first != b"; HEADER_BLOCK_START\n" or not second.endswith(b"\n"):
            raise ValueError("incomplete native header")
        header = first + second
        digest = hashlib.sha256("\n".join(normalized(header.decode())).encode())
        while block := stream.read(1024 * 1024):
            digest.update(block)
        return digest.hexdigest()


def warnings(row):
    return [e["code"] for e in row["events"] if e["op"] == "warning"]


def measurement(row, mesh, layers, settings):
    evidence = row["evidence"]
    output = row["result"]["output"]
    if row["placed"] != [mesh] or row["layers"] != layers or not row["printEnd"]:
        raise ValueError("wrong or incomplete capacity plate")
    if gate.sha(evidence["settings"].encode()) != settings:
        raise ValueError("different capacity settings")
    if warnings(row) != ["orca.1000C001"]:
        raise ValueError("processor warning drift")
    if evidence["postBytes"] != output["bytes"] or evidence["refusedGrowth"]:
        raise ValueError("incomplete postprocessing")
    gate.check_digest(row["digest"])
    gate.check_digest(output["sha256"])
    return {
        "output": output,
        "capacity": evidence["capacity"],
        "scratch": evidence["scratchBytes"],
        "firstPass": evidence["firstPassBytes"],
        "releasedBytes": evidence.get("releasedBytes"),
        "elapsedMs": row["elapsedMs"],
        "memory": row.get("memory"),
    }


def plate(rows, mesh, layers, settings):
    first, repeat = rows["first"], rows["repeat"]
    if layers == 700 and not (first.get("memory") and repeat.get("memory")):
        raise ValueError("missing nine-knurl phase measurements")
    if (
        first["digest"] != repeat["digest"]
        or first["result"]["recipe"] != repeat["result"]["recipe"]
    ):
        raise ValueError("non-repeatable plate")
    if first["result"]["output"]["bytes"] != repeat["result"]["output"]["bytes"]:
        raise ValueError("different export lengths")
    return {
        "mesh": mesh,
        "normalized": first["digest"],
        "recipe": first["result"]["recipe"],
        "estimates": first["estimates"],
        "layers": layers,
        "warnings": warnings(first),
        "runs": [measurement(r, mesh, layers, settings) for r in (first, repeat)],
    }


def native(root, name, settings, meshes):
    base = root / name
    if gate.sha(base.with_suffix(".json").read_bytes()) != settings:
        raise ValueError("native settings drift")
    for suffix, pin in meshes.items():
        if gate.sha(base.with_suffix(suffix).read_bytes()) != pin:
            raise ValueError("native input drift")
    gcode = base.with_suffix(".gcode")
    if base.with_suffix(".gcode.warnings").read_bytes() != b"1000C001\n":
        raise ValueError("native processor warning drift")
    return native_digest(gcode)


def compare(root, capture, jobs, nine):
    if provenance.pins(root / "plate.sha256") != {"native-build/reference": NATIVE}:
        raise ValueError("unexpected reference executable")
    boxes = {".stl": MESHES["original"], ".moved.stl": MESHES["moved"]}
    for group in ("results", "repeat"):
        pair = capture[group]["pair"]
        if pair["placed"] != list(boxes.values()) or warnings(pair) != [
            "orca.1000C001"
        ]:
            raise ValueError("unexpected pair placement or warning")
    pair_digest = native(root, "pair", jobs["pair"]["settings"], boxes)
    nine_digest = native(root, "nine", jobs["original"]["settings"], {".stl": NINE})
    if pair_digest != jobs["pair"]["normalized"] or nine_digest != nine["normalized"]:
        raise ValueError(
            f"native export disagreement: pair={pair_digest}, nine={nine_digest}"
        )
    return {"executable": NATIVE, "pair": pair_digest, "nine": nine_digest}


def check_boundaries(edges, control):
    # Both one-byte-short jobs must reach the same final block. A failure
    # while writing the first pass would not exercise either boundary.
    output, scratch = edges["output"], edges["scratch"]
    refused = scratch["refusedGrowth"]
    if refused <= 0 or output["refusedGrowth"] != 0:
        raise ValueError("wrong refusal channel")
    for row in (output, scratch):
        if row["firstPassBytes"] != control["firstPass"]:
            raise ValueError("partial first pass")
        if row["postBytes"] + refused != control["output"]["bytes"]:
            raise ValueError("wrong final block")
        if row["scratchBytes"] + refused != control["scratch"]:
            raise ValueError("wrong scratch boundary")
    return edges


def check_compact(capture, variant):
    if capture["large"] is None:
        raise ValueError("compact replay requires native capacity comparison")
    for group in (capture["expanded"], capture["large"]):
        for key in ("first", "repeat"):
            evidence = group[key]["evidence"]
            if not 0 < evidence["capacity"] <= 2047 * 1024**2:
                raise ValueError("unexpected compact capacity")
            if variant in ("extent", "sections"):
                check_released(evidence)


def check_released(evidence):
    # Wide and nine both cross the promotion threshold on both passes.
    # Retiring their backing stores must not refund any logical growth.
    first, post = evidence["firstPassBytes"], evidence["postBytes"]
    if (
        min(first, post) < 1024**2
        or evidence.get("releasedBytes") != first + post
        or evidence["scratchBytes"] < first + post
    ):
        raise ValueError("unexpected extent scratch accounting")


def read_section_counts(evidence):
    counts = evidence.get("sections")
    if not isinstance(counts, dict) or set(counts) != {"calls", "checks", "hits"}:
        raise ValueError("missing or unexpected section counters")
    if any(type(n) is not int or n < 0 for n in counts.values()):
        raise ValueError("invalid section counts")
    return counts


def check_section_work(counts, layers):
    calls, checks, hits = counts["calls"], counts["checks"], counts["hits"]
    # Nine islands with both wall passes except on the last layer. Each
    # independent check requires two real generations, even after eviction.
    if calls != 9 * (2 * layers - 1) or hits + 2 * checks > calls:
        raise ValueError(f"inconsistent section work: {counts}")
    if (hits and not checks) or (layers == 700 and not hits):
        raise ValueError(f"missing checked section reuse: {counts}")
    return calls - hits


def check_sections(group, layers):
    counts = read_section_counts(group["first"]["evidence"])
    generations = check_section_work(counts, layers)
    others = [group["repeat"]["evidence"]]
    if layers == 5:
        # These refusals happen during export, after the same perimeter work.
        others.append(group["standard"]["evidence"])
        others.extend(group["boundaries"][name] for name in ("output", "scratch"))
    for evidence in others:
        if read_section_counts(evidence) != counts:
            raise ValueError("section counters changed across retries")
    return {**counts, "generations": generations}


def check_standard(name, row):
    expected = "timeout" if name == "nine" else "limit"
    if row["budget"] != STANDARD or row["failure"] != expected or not row["loaded"]:
        raise ValueError(f"wrong standard refusal: {name}")
    if name in ("nine-fine", "nine-scaled") and row["evidence"]["scratchBytes"]:
        raise ValueError(f"height refusal after scratch growth: {name}")
    return expected


def short_limits(capture, wide):
    cases = {
        "wide": capture["expanded"]["standard"],
        "nine-fine": capture["refusals"]["nine-fine"],
        "nine-scaled": capture["refusals"]["nine-scaled"],
    }
    check_wide(cases["wide"]["evidence"], wide)
    return {
        "budget": STANDARD,
        "failures": {name: check_standard(name, row) for name, row in cases.items()},
        "wide": cases["wide"]["evidence"],
    }


def standard_limits(capture, wide):
    """The historical large-plate replay must still exercise the watchdog."""
    limits = short_limits(capture, wide)
    if capture["large"] is not None:
        limits["failures"]["nine"] = check_standard("nine", capture["large"]["standard"])
    return limits


def check_wide(evidence, control):
    # The bounded writer rejects a whole block before it reaches MEMFS.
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


def measure_exports(capture, jobs, variant):
    if variant in ("compact", "extent", "sections"):
        check_compact(capture, variant)
    settings = jobs["original"]["settings"]
    wide = plate(capture["expanded"], WIDE, 5, settings)
    if wide["normalized"] != WIDE_OUTPUT:
        raise ValueError("changed wide plate")
    result = {
        "status": "blocked",
        "pins": capture["pins"],
        "closed": capture["closed"],
        "peakBytes": capture["peak"],
        "refusals": capture["refusals"],
        "wide": wide,
        "oneByteShort": check_boundaries(
            capture["expanded"]["boundaries"], wide["runs"][0]
        ),
        "native": None,
    }
    if capture["large"] is not None:
        nine = plate(capture["large"], NINE, 700, settings)
        if nine["normalized"] != NINE_OUTPUT:
            raise ValueError("changed nine-knurl export")
        result["nine"] = nine
    if variant == "sections":
        result["sections"] = {
            "nine": check_sections(capture["large"], 700),
            "wide": check_sections(capture["expanded"], 5),
        }
    return result


def measure(capture, jobs, variant):
    result = measure_exports(capture, jobs, variant)
    result["standard"] = standard_limits(capture, result["wide"]["runs"][0])
    if capture["large"] is not None:
        deadline = capture["large"]["boundaries"]
        if deadline["reason"] != "timeout" or deadline["elapsedMs"] < 60_000:
            raise ValueError("missing SDK deadline evidence")
        result["deadline"] = deadline
    return result


def evaluate(capture, jobs, root, variant):
    result = measure(capture, jobs, variant)
    if capture["large"] is not None:
        result["native"] = compare(root, capture, jobs, result["nine"])
    return result
