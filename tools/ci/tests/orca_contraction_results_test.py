"""The recorded mismatch is useful only as a complete, negative control."""

import io
import json
import unittest
from copy import deepcopy
from importlib import import_module

results = import_module("engines.orca-adapter.contraction_results")


class ContractionResults(unittest.TestCase):
    def setUp(self):
        self.rows = list(results.expected())

    def check(self, rows, *, failure=True):
        log = io.StringIO()
        print("build output", file=log)
        for index, row in enumerate(rows):
            prefix = "2026-12-31T06:07:19.2454864Z " if index % 2 else ""
            print(prefix + "contraction", json.dumps(row), file=log)
        if failure:
            print("ValueError: full export mismatch: 100/nine, 101/nine, 001/pair, 001/nine, 000/pair, "
                  "000/nine, 010/pair, 010/nine, 011/pair, 011/nine", file=log)
        log.seek(0)
        return results.verify(log)

    def test_clipping_independent_pairs_and_four_distinct_nine_outputs(self):
        summary = self.check(self.rows)
        self.assertEqual(summary["status"], "blocked")
        self.assertEqual(summary["mismatches"], 10)
        self.assertEqual(summary["pair"], {"width": 4, "flow": 0, "clipping": 0})
        self.assertEqual(summary["nine"], {"width": 4, "flow": 4, "clipping": 0})
        for name, distinct in (("pair", 2), ("nine", 4)):
            by_mode = {r["mode"]: r for r in self.rows if r["plate"] == name}
            self.assertEqual(len(by_mode), 8)
            self.assertEqual(len({r["normalized"] for r in by_mode.values()}), distinct)
            self.assertTrue(by_mode["111"]["matchesControl"])
            self.assertFalse(by_mode["000"]["matchesControl"])
            self.assertEqual(by_mode["000"]["normalized"], results.AMD64[name][1])
            self.assertEqual(by_mode["000"]["normalized"], by_mode["001"]["normalized"])

    def test_missing_repeated_or_reordered_records_fail(self):
        with self.assertRaises(ValueError):
            self.check(self.rows, failure=False)
        for bad in ([], self.rows[:-1], self.rows + self.rows[:1], self.rows[::-1]):
            with self.assertRaises(ValueError):
                self.check(bad)

    def test_same_size_does_not_hide_content_driver_or_projection_drift(self):
        for field, changed in (
            ("normalized", "0" * 64), ("driver", "1" * 64), ("matchesControl", True), ("matchesControl", 0),
            ("first", {}), ("changed", {}), ("mode", "111"), ("plate", "pair"),
        ):
            rows = deepcopy(self.rows)
            row = next(r for r in rows if r["mode"] == "100" and r["plate"] == "nine")
            row[field] = changed
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.check(rows)
