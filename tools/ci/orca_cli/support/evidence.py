"""Opt-in regression: three matches and one mandatory prime-tower refusal."""

import os
import unittest
from pathlib import Path

from tools.ci.orca_cli.support import report


class LedgeEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(os.environ["ORCA_CLI"])
        cls.workers = report.verified_inputs(cls.root)

    def compare(self, name):
        result = report.load(self.root, name, self.workers)
        self.assertTrue(result["normalizedRepeatEqual"])
        self.assertEqual(result["worker"], result["repeat"])
        for source in ("native", "worker"):
            observed = result[source]
            self.assertTrue(observed["settingsEqual"])
            self.assertTrue(observed["effectiveEqual"])
            self.assertTrue(observed["warningsEqual"])
            self.assertEqual(observed["byTool"], result["byTool"])
        return result

    def test_warning_reaches_page_once_before_the_result(self):
        result = self.compare("unsupported")
        self.assertEqual(result["status"], "match")
        self.assertEqual(result["warnings"][0]["text"], report.CANTILEVER)
        self.assertEqual(result["byTool"].keys(), {"T0"})
        self.assertNotIn("Support", result["byTool"]["T0"])
        self.assertNotIn("Support interface", result["byTool"]["T0"])

    def test_two_real_single_slot_support_strategies(self):
        for name, base, interface in (("tree", 4848, 78), ("supported", 159, 124)):
            with self.subTest(name=name):
                result = self.compare(name)
                self.assertEqual(result["status"], "match")
                self.assertEqual(result["warnings"], [])
                self.assertEqual(result["byTool"].keys(), {"T0"})
                self.assertEqual(result["byTool"]["T0"]["Support"], base)
                self.assertEqual(result["byTool"]["T0"]["Support interface"], interface)

    def test_two_slot_refusals_are_distinct_and_confined_to_layer_one(self):
        result = self.compare("dual")
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["cli"]["tools"], ["T0"] * 4 + ["T1", "T0"] * 5)
        self.assertEqual(result["byTool"].keys(), {"T0", "T1"})
        model = result["byTool"]["T0"]
        self.assertEqual(model["Prime tower"], 1935)
        self.assertEqual(sum(model.values()) - model["Prime tower"], 831)
        self.assertNotIn("Support", model)
        self.assertNotIn("Support interface", model)
        self.assertEqual(
            result["byTool"]["T1"],
            {"Prime tower": 5504, "Support": 198, "Support interface": 124},
        )
        for source, indices, pin in (
            (
                "native",
                [1432, 2438, 3129],
                "237ec418e70c66d70f4d4784a7ce3d9d140e703970087e9423577c421314940d",
            ),
            (
                "worker",
                [3226, 3565],
                "4a2497222fe22154683bdd61f854f182ebcb991d2d99d4b3b48946aa64a21866",
            ),
        ):
            with self.subTest(source=source):
                observed = result[source]
                self.assertFalse(observed["match"])
                self.assertEqual(observed["summary"]["export"], pin)
                changes = observed["firstTenCommandDifferences"]
                self.assertEqual([c["cli"]["index"] for c in changes], indices)
                self.assertEqual({c["cli"]["role"] for c in changes}, {"Prime tower"})
                self.assertEqual(
                    observed["layers"],
                    [
                        {
                            "layer": 1,
                            "xyz": len(indices),
                            "e": 0,
                            "maxFeedDelta": 0,
                            "countDelta": 0,
                        }
                    ],
                )
