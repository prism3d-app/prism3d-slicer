"""Offline #210 regression: the expected failure is not an alternate pass."""

import json
import sys
from pathlib import Path

from . import contraction_results as arm, fma_replay as fma

# Map to #204's independent normalized outputs. The projection counts,
# however, compare to AMD64 base (000), not ARM64's original (111).
ARM_MODE = {"base": "000", "width": "100", "both": "110", "flow": "010", "avx": "000"}


def vs_base(mode, name):
    if name == "pair":
        return arm.projections(14 if mode in ("width", "both") else 0)
    if mode == "width":
        return arm.projections(699)
    if mode in ("flow", "both"):
        return arm.projections(696 if mode == "flow" else 700, path=True)
    return arm.projections()


def expected():
    pins = fma.reviewed()
    controls = {(row["mode"], row["plate"]): row for row in arm.expected()}
    for mode, equivalent in ARM_MODE.items():
        for name in ("pair", "nine"):
            row = controls[equivalent, name]
            yield {
                "mode": mode, "plate": name, "driver": pins[f"fma/{mode}"],
                "bytes": row["bytes"], "normalized": row["normalized"],
                "matchesControl": row["matchesControl"], "matchesPrediction": True,
                "vsBase": vs_base(mode, name),
            }


def verify(log):
    rows, mismatches = arm.check_matrix(log, "fma", expected())
    matches = {"pair": [], "nine": []}
    for row in rows:
        if row["matchesControl"]:
            matches[row["plate"]].append(row["mode"])
    return {
        "status": "blocked", "predictions": len(rows),
        "mismatches": mismatches, "matchesControl": matches,
    }


if __name__ == "__main__":
    path, = sys.argv[1:]
    with Path(path).open(encoding="utf-8") as log:
        print(json.dumps(verify(log), sort_keys=True))
