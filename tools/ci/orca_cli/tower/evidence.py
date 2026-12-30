"""Exact release exports, plus a mandatory processor-only warning refusal."""

import os
import unittest
from pathlib import Path

from tools.ci.orca_cli.tower import report


class TowerEvidence(unittest.TestCase):
    def test_all_ledge_paths_against_release(self):
        root = Path(os.environ["ORCA_CLI"])
        workers = report.verified_inputs(root)
        for name in report.ledge.RELEASE:
            with self.subTest(name=name):
                result = report.load(root, name, workers)
                release = result["release"]
                self.assertEqual(release["status"], "match")
                self.assertTrue(release["normalizedRepeatEqual"])
                for source in ("native", "worker", "repeat"):
                    observed = release[source]
                    self.assertEqual(observed["summary"], release["cli"])
                    self.assertEqual(observed["byTool"], release["byTool"])
                    self.assertTrue(observed["warningsEqual"])
                    self.assertEqual(observed["firstTenCommandDifferences"], [])
                self.assertEqual(
                    release["plateWarning"],
                    report.ledge.CANTILEVER if name == "unsupported" else "",
                )
                self.assertEqual(result["validation"]["native"], "passed (warnings fatal)")
                self.assertIsNone(result["validation"]["cli"])
                processor = result["processor"]
                self.assertTrue(processor["match"])
                self.assertIsNone(processor["cli"])
                slots = ["0", "1"] if name == "dual" else ["0"]
                self.assertEqual(processor["native"][0]["params"], slots)
                self.assertEqual(
                    processor["trigger"],
                    {
                        "highestBedC": 55,
                        "vitrificationC": [45] * len(slots),
                        "affectedSlots": slots,
                    },
                )
                self.assertEqual(result["status"], "blocked")
                self.assertEqual(
                    result["blockers"], ["processor warnings absent from CLI receipt"]
                )
