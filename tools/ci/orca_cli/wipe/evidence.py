"""Require the two new release matches and both remaining channel refusals."""

import json
import os
import unittest
from collections import Counter
from itertools import pairwise
from pathlib import Path

from engines.orca.native import verify
from tools.ci.orca_cli.candidate import report
from tools.ci.orca_cli.wipe.width import check_trace


class WipeEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(os.environ["ORCA_CLI"])
        cls.previous = json.loads((cls.root / "worker.json").read_bytes())["candidate"]
        cls.workers = json.loads((cls.root / "fused.json").read_bytes())

    def native(self, variant, name, cli):
        base = self.root / variant / name
        fixture = "native" if name in verify.MESHES else "channel"
        self.assertEqual(
            base.with_suffix(".stl").read_bytes(),
            (self.root / fixture / f"{name}.stl").read_bytes(),
        )
        self.assertEqual(
            base.with_suffix(".json").read_bytes(), cli["settings"].encode()
        )
        return report.normalized(base.with_suffix(".gcode").read_bytes().decode())

    def test_native_flag_alone_switches_between_complete_box_exports(self):
        for name in verify.MESHES:
            with self.subTest(name=name):
                cli = json.loads((self.root / f"{name}.cli.json").read_bytes())
                release = report.verified_release(name, cli)
                before = report.normalized(self.previous[name]["gcode"])
                self.assertNotEqual(before, release)
                self.assertEqual(self.native("separate", name, cli), before)
                self.assertEqual(self.native("contracted", name, cli), release)
                for variant in ("separate", "contracted"):
                    trace = (self.root / variant / f"{name}.trace").read_text()
                    check_trace(trace, contracted=variant == "contracted")

    def test_fused_worker_repeats_native_and_only_changes_feeds(self):
        for name in report.RELEASE:
            with self.subTest(name=name):
                cli = json.loads((self.root / f"{name}.cli.json").read_bytes())
                old = self.previous[name]
                control = self.workers["instrumented"][name]
                self.assertEqual(
                    report.compare_slice(name, cli, control),
                    report.compare_slice(name, cli, old),
                )
                native = self.native("contracted", name, cli)
                self.check_feed_changes(name, old["gcode"], native, cli["gcode"])
                for slot in ("candidate", "repeat"):
                    worker = self.workers[slot][name]
                    self.assertEqual(report.normalized(worker["gcode"]), native)
                    result = report.compare_slice(name, cli, worker)
                    self.assertTrue(result["settingsEqual"])
                    self.assertTrue(result["quiet"])
                    self.assertTrue(result["effectiveEqual"])
                    if name in verify.MESHES:
                        self.assertEqual(result["status"], "match")
                    else:
                        self.check_refusal(name, result)

    def check_feed_changes(self, name, previous, new, cli):
        old = report.normalized(previous)
        changes = Counter(
            (old[i - 1], a, b)
            for i, (a, b) in enumerate(zip(old, new, strict=True))
            if a != b
        )
        wipes, infill, narrow = {
            "original": (14, 0, 0),
            "moved": (14, 0, 0),
            "south": (16, 14, 2),
            "west": (13, 12, 0),
        }[name]
        expected = Counter(
            {
                (";WIPE_START", "G1 F9741.91", "G1 F9741.909"): wipes,
                (";WIDTH:0.419999", "G1 F9741.91", "G1 F9741.909"): infill,
                (";WIDTH:0.392744", "G1 F10500.908", "G1 F10500.907"): narrow,
            }
        )
        self.assertEqual(changes, expected)
        # Counts are diagnostic, not a substitute for the full export check.
        release = Counter(pairwise(report.normalized(cli)))
        for (marker, _, feed), count in expected.items():
            self.assertEqual(release[marker, feed], count)

    def check_refusal(self, name, result):
        first, path, layers, export = {
            "south": (
                468,
                1008,
                list(range(4, 12)),
                "d3a4e6c0be947974dfa6993fc6e11c06a222f431ef8437803a5a289204fd2290",
            ),
            "west": (
                133,
                722,
                [3, 10, 11, 13],
                "3c4e8adcc5765e63a6d05a372185172025dedc32f9f54be3728892b2a72f4946",
            ),
        }[name]
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["wasm"]["export"], export)
        self.assertEqual(result["first"]["index"], first)
        self.assertEqual(result["firstPath"]["native"]["index"], path)
        self.assertEqual([d["layer"] for d in result["layers"] if d["xyz"]], layers)
