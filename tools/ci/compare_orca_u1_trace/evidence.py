"""Opt-in regression test for #20. Success means reproducing a refusal."""

import json
import os
import unittest
from pathlib import Path

from engines.orca.native import verify
from tools.ci import compare_orca_u1 as u1

FIRST = 14514284786278117030
SECOND = 4620546740167642908
MONOTONIC_LAYERS = (1, 2, 3, 11, 12, 13, 14, 15)


class DirectionEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(os.environ["U1_TRACE"])
        verify.verify(cls.root / "native")
        cls.browser = json.loads((cls.root / "browser.json").read_text())

    def test_intervention_reproduces_only_the_blocked_stream(self):
        for name in u1.NATIVE:
            with self.subTest(placement=name):
                native = u1.read_plan(self.root / "native" / f"{name}.gcode")
                control = u1.read_plan(self.root / "control" / f"{name}.gcode")
                skip = u1.read_plan(self.root / "skip" / f"{name}.gcode")
                stock = u1.inspect(self.browser["stock"][name]["gcode"].encode())
                traced = u1.inspect(self.browser["instrumented"][name]["gcode"].encode())
                self.assertEqual(control, native)
                self.assertEqual(traced, stock)
                self.assertEqual(skip, stock)
                report = u1.compare(native, stock, name)
                self.assertEqual(report["status"], "blocked")
                self.assertEqual(report["native"]["commands"], u1.NATIVE[name])
                self.assertEqual(report["wasm"]["commands"], u1.BLOCKED_WASM[name])
                self.assertEqual(report["wasm"]["effective"], u1.EFFECTIVE)
                changed = [d["layer"] for d in report["layers"] if d["xyz"]]
                self.assertEqual(changed, [1, 2, 3, 11, 12, 13])

    def test_singleton_draw_and_selected_direction(self):
        for name in u1.NATIVE:
            with self.subTest(placement=name):
                native = (self.root / "control" / f"{name}.log").read_text().splitlines()
                skip = (self.root / "skip" / f"{name}.log").read_text().splitlines()
                wasm = self.browser["instrumented"][name]["log"]
                self.assertEqual(self.browser["stock"][name]["log"], [])
                self.assertEqual(skip, [line.replace("skip=0", "skip=1") for line in wasm])
                prefix = f"U1 regions=1 queue=1 skip=0 index=0 first={FIRST} second={SECOND}"
                self.assertEqual(native[0], f"{prefix} draw={SECOND} flipped=0 costs=0,0")
                self.assertEqual(wasm[0], f"{prefix} draw={FIRST} flipped=1 costs=0,0")
                self.assertEqual(native[2], "U1 layer=1 xy=3992923,-2078785->3279643,-2792066")
                self.assertEqual(wasm[2], "U1 layer=1 xy=3078785,-2992923->3792066,-2279642")
                # The first orientation tried need not win when costs differ.
                self.assertEqual(
                    [line for line in native if "selected=" in line],
                    [f"U1 layer={i} selected={int(i not in (1, 3, 11, 13))}" for i in MONOTONIC_LAYERS],
                )
                self.assertEqual(
                    [line for line in wasm if "selected=" in line],
                    [f"U1 layer={i} selected=1" for i in MONOTONIC_LAYERS],
                )
                self.assertIn("U1 time=2.58623672 target=4.00400019", native)
                self.assertIn("U1 time=2.58773899 target=4.00400019", wasm)
                self.assertIn("U1 layer=1 feed=3000 adjusted=2719.00017 rounded=2719", native)
                self.assertIn("U1 layer=1 feed=3000 adjusted=2720.31509 rounded=2720", wasm)
