"""Offline regression for #204's negative control, never an export gate."""

import json
import re
import sys
from pathlib import Path

from . import contraction_replay as replay

# #201 job 163762021196, native AMD64. These are failures, not alternate pins.
AMD64 = {
    "pair": (448_938, "09df5f88d83464970b478b2080eb9a479c26bedcf27f4d1c56fe81375d537e8d"),
    "nine": (149_463_679, "3a8c0fd0f90640c9d32c4821baaacb02a4bc6cd5f15c881f005336fbb39c87ba"),
}
# #204 job 163791015897, native ARM64. Keyed by width and flow only:
# the experiment must reproduce the same results with clipping on and off.
MIXED = {
    "10": (149_475_785, "0dd3c3de4219be51c02b19ec4295e27c1eb28aa22fd406b9c01f86f8c01ae0e1"),
    "01": (149_448_256, "a45f0ca8f646d4c788c8bb3ec08d2a05a7dd940d082a8dcee039b2409e91585a"),
}
STAMP = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d+Z ")
FAILURE = "ValueError: full export mismatch: "


def projections(commands=0, *, path=False):
    first_command = 2 if commands else None
    return {
        "first": {
            "commands": 1 if path else first_command, "count": 29 if path else None,
            "xy": 4 if path else None, "extrusion": 4 if path else None,
        },
        "changed": {
            "commands": commands, "count": 12 if path else 0,
            "xy": 693 if path else 0, "extrusion": 693 if path else 0,
        },
    }


def expected():
    pins = replay.reviewed()
    controls = replay.reference.controls()
    pair = {"1": (controls["pair"][2:], projections()), "0": (AMD64["pair"], projections(14))}
    nine = {
        "11": (controls["nine"][2:], projections()),
        "10": (MIXED["10"], projections(696, path=True)),
        "01": (MIXED["01"], projections(699)),
        "00": (AMD64["nine"], projections(700, path=True)),
    }
    for mode in replay.MODES:
        for name, case in (("pair", pair[mode[0]]), ("nine", nine[mode[:2]])):
            (size, digest), differences = case
            yield {
                "mode": mode, "plate": name, "driver": pins[f"matrix/{mode}"],
                "bytes": size, "normalized": digest,
                "matchesControl": (size, digest) == controls[name][2:], **differences,
            }


def contrasts(digests):
    # Four paired comparisons per unit, keeping the other two switches fixed.
    result = {}
    for index, label in enumerate(("width", "flow", "clipping")):
        result[label] = sum(
            digest != digests[mode[:index] + "1" + mode[index + 1:]]
            for mode, digest in digests.items() if mode[index] == "0"
        )
    return result


def records(log):
    for raw in log:
        line = STAMP.sub("", raw.rstrip("\r\n"))
        if line.startswith("contraction "):
            yield json.loads(line.removeprefix("contraction "))
        elif line.startswith(FAILURE):
            yield line


def verify(log):
    rows = records(log)
    digests = {"pair": {}, "nine": {}}
    failures = []
    for wanted in expected():
        row = next(rows, None)
        key = f'{wanted["mode"]}/{wanted["plate"]}'
        # JSON booleans must not compare equal to Python integers.
        if json.dumps(row, sort_keys=True) != json.dumps(wanted, sort_keys=True):
            raise ValueError(f"missing or changed contraction evidence at {key}")
        digests[row["plate"]][row["mode"]] = row["normalized"]
        if not row["matchesControl"]:
            failures.append(key)
    if next(rows, None) != FAILURE + ", ".join(failures) or next(rows, None) is not None:
        raise ValueError("expected one complete failed comparison")
    return {
        "status": "blocked", "mismatches": len(failures),
        **{name: contrasts(values) for name, values in digests.items()},
    }


if __name__ == "__main__":
    path, = sys.argv[1:]
    with Path(path).open(encoding="utf-8") as log:
        print(json.dumps(verify(log), sort_keys=True))
