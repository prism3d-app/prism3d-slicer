"""A limit must stop the last write, not an earlier stage or the watchdog."""

import unittest
from copy import deepcopy
from importlib import import_module

full = import_module("engines.orca-adapter.sdk_full")
envelope = full.envelope


class WorkloadEnvelope(unittest.TestCase):
    def setUp(self):
        self.control = {"output": {"bytes": 149_460_362}, "scratch": 299_156_067, "firstPass": 149_433_950}
        counts = {"calls": 12591, "checks": 126, "hits": 12276}
        exact = {"timeoutMs": 120_000, "outputBytes": 149_460_362, "scratchBytes": 299_156_067}
        first = {
            "result": {"output": self.control["output"]}, "estimates": {}, "timing": {"downloadMs": 83_470},
            "evidence": {"scratchBytes": exact["scratchBytes"], "sections": counts},
            "budget": envelope.BUDGET.copy(),
        }
        self.group = {"standard": None, "first": first, "repeat": deepcopy(first), "boundaries": {}}
        self.group["repeat"]["budget"] = exact
        for name, key in (("output", "outputBytes"), ("scratch", "scratchBytes")):
            self.group["boundaries"][name] = {
                "failure": "limit", "sdkReason": "engine", "loaded": True, "elapsedMs": 75_000,
                "budget": {**exact, key: exact[key] - 1},
                "evidence": {
                    "sections": counts.copy(), "firstPassBytes": self.control["firstPass"],
                    "postBytes": exact["outputBytes"] - 100, "scratchBytes": exact["scratchBytes"] - 100,
                    "refusedGrowth": 100 if name == "scratch" else 0,
                },
            }

    def check(self, group):
        full.check_retry("nine", group, envelope.BUDGET)
        facts = envelope.check_large(group, self.control)
        envelope.check_receipt({
            "standard": {"failures": {}}, "envelope": facts, "nine": {"runs": [self.control, self.control]},
            "downloadMs": [group[key]["timing"]["downloadMs"] for key in ("first", "repeat")],
        })
        return facts

    def test_only_a_complete_exact_retry_and_both_final_write_refusals_count(self):
        self.assertEqual(self.check(self.group)["finalBlockBytes"], 100)
        for path, value in (
            ("standard", {"failure": "timeout"}), ("first.budget.timeoutMs", 900_000),
            ("repeat.budget.outputBytes", 149_460_363), ("repeat.budget.scratchBytes", 299_156_066),
            ("first.timing.downloadMs", 120_001), ("repeat.timing.downloadMs", float("nan")),
            ("boundaries.scratch.elapsedMs", 120_001), ("boundaries.scratch.failure", "timeout"),
            ("boundaries.output.sdkReason", "timeout"), ("boundaries.output.loaded", False),
            ("boundaries.scratch.result", {}), ("boundaries.output.gcode", "partial"),
            ("boundaries.output.budget.outputBytes", 149_460_362),
            ("boundaries.scratch.budget.scratchBytes", 299_156_065),
            ("boundaries.scratch.evidence.firstPassBytes", 7_906_006),
            ("boundaries.output.evidence.postBytes", 0), ("boundaries.output.evidence.refusedGrowth", 100),
            ("boundaries.scratch.evidence.refusedGrowth", 99), ("boundaries.output.evidence.sections.hits", 0),
        ):
            group = deepcopy(self.group)
            *keys, field = path.split(".")
            row = group
            for key in keys:
                row = row[key]
            row[field] = value
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.check(group)

    def test_reject_wrong_cgroup_before_reading_downloads(self):
        for limit, peak in ((5 * 1024**3, 1), (envelope.MEMORY, 0), (envelope.MEMORY, envelope.MEMORY + 1)):
            with self.assertRaisesRegex(ValueError, "container"):
                envelope.measure({"memoryLimit": limit, "peak": peak}, {})
