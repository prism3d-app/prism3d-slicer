"""Opt-in assertions on the JSON report from a fresh, blocked U1 run."""

import json
import os
import unittest
from pathlib import Path


class Regression(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = json.loads(Path(os.environ["U1_REPORT"]).read_bytes())

    def test_complete_matrix_stays_blocked(self):
        self.assertEqual(self.result["status"], "blocked")
        self.assertEqual(self.result["qualification"], "blocked")
        self.assertEqual(self.result["blocked"], ["missing resource evidence"])
        self.assertEqual(
            self.result["widthControl"]["blocked"],
            [
                "south/release",
                "west/release",
                "missing resource evidence",
            ],
        )
        self.assertIsNone(self.result["resources"])
        self.assertEqual(set(self.result["historicalResources"]), {"stock", "fine"})
        for session in self.result["historicalResources"].values():
            self.assertEqual(session["status"], "blocked")
            self.assertEqual(
                [r.get("outcome") for r in session["events"]],
                [
                    None,
                    "deadline",
                    "returned",
                    "cancelled",
                    "returned",
                    "returned",
                    None,
                ],
            )

    def test_old_workers_fail_at_both_placements(self):
        for name in ("original", "moved"):
            row = self.result["historical"][name]
            self.assertEqual(row["status"], "blocked")
            self.assertEqual(row["first"]["index"], 107)
            self.assertEqual(row["first"]["native"]["text"], "G1 F2719")
            self.assertEqual(row["first"]["wasm"]["text"], "G1 F2720")
            self.assertEqual(row["cliSettings"]["equal"], 787)
            self.assertEqual(
                [layer["layer"] for layer in row["layers"] if layer["xyz"]],
                [1, 2, 3, 11, 12, 13],
            )

    def test_same_source_parity_is_not_release_parity(self):
        for name, xyz in (
            ("original", None),
            ("moved", None),
            ("south", 1008),
            ("west", 722),
        ):
            pair = self.result["widthControl"]["comparisons"][name]
            self.assertEqual(pair["core"]["status"], "match")
            row = pair["release"]
            runs = list(row["runs"].values())
            self.assertEqual(len({r["settings"] for r in runs}), 1)
            self.assertEqual(len({r["effective"] for r in runs}), 1)
            self.assertTrue(row["normalizedRepeatable"])
            self.assertTrue(all(r["warnings"] == [] for r in runs))
            if xyz is None:
                self.assertEqual(row["status"], "match")
                self.assertIsNone(row["first"])
            else:
                self.assertEqual(row["status"], "blocked")
                self.assertEqual(row["firstPath"]["native"]["index"], xyz)

    def test_geometry_variant_matches_both_references_but_has_no_resource_pass(self):
        expected = {"original": 1619, "moved": 1619, "south": 3524, "west": 3525}
        for name, count in expected.items():
            for reference in ("core", "release"):
                row = self.result["comparisons"][name][reference]
                old = self.result["widthControl"]["comparisons"][name][reference]
                self.assertNotEqual(row["case"]["browser"], old["case"]["browser"])
                self.assertEqual(row["status"], "match")
                self.assertIsNone(row["first"])
                self.assertIsNone(row["firstPath"])
                self.assertTrue(row["normalizedRepeatable"])
                self.assertEqual(
                    row["runs"]["browser"]["measurements"]["commandCount"], count
                )
