"""Negative controls for normal-budget, not expanded, SDK observations."""

import unittest
from copy import deepcopy
from importlib import import_module

capacity = import_module("engines.orca-adapter.capacity")


class StandardLimits(unittest.TestCase):
    def setUp(self):
        row = {"budget": capacity.STANDARD, "failure": "limit", "loaded": True}
        height = row | {"evidence": {"scratchBytes": 0}}
        self.wide = {
            "firstPass": 500000,
            "output": {"bytes": 600000},
            "scratch": 1100040,
        }
        self.partial = {
            "postBytes": 490000,
            "firstPassBytes": 500000,
            "scratchBytes": 990040,
            "refusedGrowth": 0,
        }
        self.capture = {
            "expanded": {"standard": row | {"evidence": self.partial}},
            "refusals": {"nine-fine": height, "nine-scaled": height},
            "large": {"standard": row | {"failure": "timeout"}},
        }

    def test_absent_deadline_run_is_not_evidence(self):
        report = capacity.standard_limits(self.capture, self.wide)
        self.assertEqual(report["failures"]["nine"], "timeout")
        self.capture["large"] = None
        short = capacity.standard_limits(self.capture, self.wide)
        self.assertNotIn("nine", short["failures"])
        self.assertEqual(short["wide"]["postBytes"], 490000)

    def test_wrong_budget_or_refusal_stage_is_not_a_pass(self):
        extended = capacity.STANDARD | {"timeoutMs": 900000}
        for group, key, field, value in (
            ("large", "standard", "failure", "limit"),
            ("expanded", "standard", "loaded", False),
            ("expanded", "standard", "budget", extended),
            ("refusals", "nine-fine", "evidence", {"scratchBytes": 1}),
            ("refusals", "nine-scaled", "failure", "timeout"),
        ):
            changed = deepcopy(self.capture)
            changed[group][key][field] = value
            with self.subTest(key=key, field=field), self.assertRaises(ValueError):
                capacity.standard_limits(changed, self.wide)

    def test_output_refusal_is_not_scratch_or_first_pass_failure(self):
        for field, value in (
            ("postBytes", 0),
            ("postBytes", 524289),
            ("firstPassBytes", 499999),
            ("refusedGrowth", 1),
            ("scratchBytes", 990041),
        ):
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                capacity.check_wide(self.partial | {field: value}, self.wide)
