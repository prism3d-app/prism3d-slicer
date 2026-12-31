"""Check both matching and negative rows of the reverse AMD64 experiment."""

import io
import json
import unittest
from importlib import import_module

results = import_module("engines.orca-adapter.fma_results")
FAILURE = "ValueError: full export mismatch: base/pair, base/nine, width/nine, flow/pair, flow/nine, avx/pair, avx/nine"


class FmaResults(unittest.TestCase):
    def setUp(self):
        self.rows = list(results.expected())

    def check(self, rows, failure=FAILURE):
        lines = ["build output", *(f"2026-12-31T09:55:30.1234567Z fma {json.dumps(row)}" for row in rows)]
        return results.verify(io.StringIO("\n".join([*lines, failure]) + "\n"))

    def test_only_combined_matches_both_and_avx_is_a_negative_control(self):
        self.assertEqual(self.check(self.rows), {
            "status": "blocked", "predictions": 10, "mismatches": 7,
            "matchesControl": {"pair": ["width", "both"], "nine": ["both"]},
        })
        by_case = {(row["mode"], row["plate"]): row for row in self.rows}
        for name in ("pair", "nine"):
            base = by_case["base", name]
            avx = by_case["avx", name]
            self.assertNotEqual(base["driver"], avx["driver"])
            self.assertEqual(base["normalized"], avx["normalized"])
            self.assertEqual(by_case["both", name]["normalized"], results.fma.reference.controls()[name][-1])
        self.assertEqual(by_case["width", "nine"]["vsBase"]["changed"]["commands"], 699)
        self.assertEqual(by_case["flow", "nine"]["vsBase"]["changed"]["commands"], 696)
        self.assertEqual(by_case["both", "nine"]["vsBase"]["first"]["xy"], 4)

    def test_incomplete_matrix_and_wrong_refusals_are_not_the_expected_failure(self):
        for rows in ([], self.rows[:-1], self.rows[::-1], self.rows + self.rows[:1]):
            with self.assertRaises(ValueError):
                self.check(rows)
        for failure in ("", FAILURE.replace("width/nine", "both/nine"), FAILURE + "\n" + FAILURE):
            with self.assertRaises(ValueError):
                self.check(self.rows, failure)

    def test_a_prediction_flag_cannot_substitute_for_independent_evidence(self):
        for key, value in (
            ("matchesPrediction", False), ("matchesPrediction", 1), ("matchesControl", False),
            ("normalized", "0" * 64), ("bytes", 149_463_679), ("driver", "a" * 64), ("vsBase", {}),
        ):
            rows = [dict(row) for row in self.rows]
            row = next(r for r in rows if r["mode"] == "both" and r["plate"] == "nine")
            row[key] = value
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "both/nine"):
                self.check(rows)
