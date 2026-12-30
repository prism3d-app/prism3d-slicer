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
                self.assertTrue(result["processor"]["match"])
                self.assertEqual(result["status"], "blocked")
                self.assertEqual(
                    result["blockers"], ["processor warnings absent from CLI receipt"]
                )
