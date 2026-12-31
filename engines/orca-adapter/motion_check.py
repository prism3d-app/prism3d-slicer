"""Bind the local motion diagnostic to the checked SDK and native exports."""

import hashlib
import json
import math
import sys
from pathlib import Path

from qualification.comparisons import gate

from . import artifacts, capacity, evidence, reference_check as reference, stream_trace

ROLES = (*stream_trace.ROLES.values(), "Bridge", "Overhang wall", "Gap infill", "other")
OTHER = {
    "zLayers", "toolLayers", "temperatureLayers", "fanLayers", "accelerationLayers", "unclassifiedLayers",
    "velocityLimitLayers", "pressureAdvanceLayers", "objectBoundaryLayers", "resetLayers", "jerkLayers",
    "changedVocabularyLayers",
}
COUNTS = OTHER | {
    "layers", "controlPoints", "nativePoints", "controlSegments", "nativeSegments", "unequalCounts", "unequalFeedCounts",
    "otherCommandLayers", "progressPayloadLayers", "outerWallLayers",
}
MAXIMA = {
    "maxDistanceMm", "maxLengthChangeMm", "maxLayerEChange", "maxFeedChange",
    "maxCoverageLowerMm", "maxCoverageUpperMm", "orderedPeakCoverageUpperMm",
    "maxDepositLengthChangeMm", "maxDepositEChange", "maxOuterWallLowerMm", "maxOuterWallUpperMm",
}
LOCATIONS = {
    "maxDistanceLayer": "maxDistanceMm", "maxCoverageLayer": "maxCoverageLowerMm",
    "maxOuterWallLayer": "maxOuterWallLowerMm",
    "firstOtherLayer": "otherCommandLayers", "firstUnequalFeedLayer": "unequalFeedCounts",
}


def measurements(stats, layers):
    if set(stats) != COUNTS | MAXIMA | LOCATIONS.keys() | {"coverageWitness"}:
        raise ValueError("unexpected motion fields")
    for key in COUNTS:
        if type(stats[key]) is not int or stats[key] < 0:
            raise ValueError("invalid motion count")
    check_maxima(stats, layers)
    check_coverage(stats)
    check_witness(stats["coverageWitness"], stats["maxCoverageLowerMm"])
    if stats["layers"] != layers or min(stats["controlPoints"], stats["nativePoints"]) < layers:
        raise ValueError("incomplete motion layers")
    return stats


def check_maxima(stats, layers):
    for key in MAXIMA:
        if type(stats[key]) not in (int, float) or not math.isfinite(stats[key]) or stats[key] < 0:
            raise ValueError("invalid motion maximum")
    for location, value in LOCATIONS.items():
        if not valid_location(stats[location], stats[value], layers):
            raise ValueError("invalid motion layer")


def valid_location(index, value, layers):
    if value == 0:
        return index is None
    return type(index) is int and 1 <= index <= layers


def check_witness(witness, distance):
    if distance == 0:
        if witness is not None:
            raise ValueError("unexpected witness for zero coverage distance")
        return
    if not isinstance(witness, dict) or set(witness) != {"source", "role", "nearestRole"}:
        raise ValueError("invalid coverage witness")
    if witness["source"] not in ("sdk", "native"):
        raise ValueError("invalid coverage source")
    for key in ("role", "nearestRole"):
        if witness[key] not in ROLES:
            raise ValueError("unexpected coverage role")


def check_coverage(stats):
    for side in ("control", "native"):
        if not 0 < stats[side + "Segments"] <= stats[side + "Points"] - stats["layers"]:
            raise ValueError("invalid extrusion segment count")
    for group in ("Coverage", "OuterWall"):
        lower, upper = stats[f"max{group}LowerMm"], stats[f"max{group}UpperMm"]
        if not lower <= upper <= lower + 0.0005:
            raise ValueError("invalid extrusion distance bounds")
    if stats["orderedPeakCoverageUpperMm"] > stats["maxCoverageUpperMm"]:
        raise ValueError("invalid ordered peak coverage")
    if not 0 < stats["outerWallLayers"] <= stats["layers"]:
        raise ValueError("missing or invalid outer wall count")
    if max(stats[key] for key in OTHER) > stats["otherCommandLayers"]:
        raise ValueError("inconsistent command classifications")


def verify_case(root, capture, catalog, name, control):
    meshes, settings, size, digest = control
    row = capture[name]
    if name == "pair":
        measured = evidence.check_job(row, catalog["targets"][1], capture["pins"])
        layers = 15
    else:
        evidence.check_selection(row, catalog["targets"][0], capture["pins"])
        capacity.measurement(row, capacity.NINE, 700, settings)
        measured, layers = row["digest"], 700
    if measured != digest or gate.sha(row["evidence"]["settings"].encode()) != settings:
        raise ValueError("motion SDK control drift")
    reference.check_fields(name, row, placed=list(meshes.values()))
    reference.check_fields(name, row["result"]["output"], bytes=size)
    if capacity.warnings(row) != ["orca.1000C001"]:
        raise ValueError("motion warning drift")
    with (root / f"{name}.gcode").open("rb") as stream:
        reference.check_fields(name, row, nativeSha256=hashlib.file_digest(stream, "sha256").hexdigest())
    return measurements(row["motion"], layers)


def report(stage):
    capture = json.loads(reference.bounded(stage / "capture.json", 8 * 1024**2))
    reference.check_fields("motion", capture, platform="linux/amd64", closed=2)
    catalog = evidence.verify_build(capture, artifacts.reviewed("segmented"), evidence.OUT)
    root = stage / "result"
    motion = {
        name: verify_case(root, capture, catalog, name, control)
        for name, control in reference.controls().items()
    }
    # Measurements do not participate in the full normalized output decision.
    reference.report(root, "amd64", motion=motion)


if __name__ == "__main__":
    report(Path(sys.argv[1]))
