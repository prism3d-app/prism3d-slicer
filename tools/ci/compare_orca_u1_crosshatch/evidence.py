"""Opt-in #20 controls. The region-only candidate must still fail west."""

import json
import os
import unittest
from pathlib import Path

from tools.ci import compare_orca_u1 as u1
from tools.ci.compare_orca_u1_candidate import evidence as previous


def last_fill(lines):
    # The first layer-10 pass supplies bridge anchors, not the exported fill.
    index = max(i for i, line in enumerate(lines) if line == "U1 10 clipper 1")
    return lines[index:]


def arcs(lines, step):
    (record,) = [line for line in lines if line.startswith(f"U1 {step} ")]
    return record.split()[2:]


def before_last(lines, prefix):
    return lines[:max(i for i, line in enumerate(lines) if line.startswith(prefix))]


class CrosshatchEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(os.environ["U1_HATCH"])
        cls.baseline = json.loads((cls.root / "browser.json").read_bytes())
        cls.browser = json.loads((cls.root / "hatch.json").read_bytes())
        cls.native = (cls.root / "trace/west.log").read_text().splitlines()
        cls.swap = (cls.root / "trace/swap.log").read_text().splitlines()
        cls.worker = cls.browser["instrumented"]["west"]["log"]

    def test_tracing_preserves_exports(self):
        for name in (*u1.NATIVE, *previous.NATIVE):
            with self.subTest(name=name):
                for current, prior in (("stock", "stock"), ("instrumented", "candidate")):
                    self.assertEqual(
                        previous.normalized(self.browser[current][name]["gcode"]),
                        previous.normalized(self.baseline[prior][name]["gcode"]),
                    )
        for stem, pins in (("west", previous.NATIVE), ("swap", previous.BLOCKED)):
            text = (self.root / "trace" / f"{stem}.gcode").read_bytes().decode()
            previous.channel_plan(text, pins["west"])

    def test_previous_worker_loses_one_move_then_changes_wipe_and_travel(self):
        reference = (self.root / "channel/west.gcode").read_bytes().decode()
        native = previous.channel_plan(reference, previous.NATIVE["west"])
        blocked = self.baseline["candidate"]["west"]["gcode"]
        worker = previous.channel_plan(blocked, previous.BLOCKED["west"])
        changes, path = u1.layer_changes(native, worker)
        self.assertEqual(path["native"]["index"], 1773)
        self.assertEqual(path["native"]["text"], "G1 X34.347 Y45.13 F30000")
        self.assertEqual(path["wasm"]["text"], "G1 X36.702 Y45.653 F30000")
        self.assertEqual(
            [(d["layer"], d["xyz"], d["e"], d["countDelta"]) for d in changes if d["xyz"]],
            [(10, 40, 37, -1), (11, 25, 0, 0)],
        )
        with self.assertRaises(ValueError):
            previous.channel_plan(blocked, previous.NATIVE["west"])

    def test_only_length_ties_change_order(self):
        for lines in (self.native, self.worker):
            self.assertEqual(
                [line.split()[1] for line in lines if " pattern " in line],
                "10 4 5 6 7 8 9 10".split(),
            )
            final = last_fill(lines)
            self.assertIn("U1 10 clipped 12", final)
            self.assertIn("U1 10 filtered 12", final)
            self.assertEqual(len(arcs(final, "arcs")), 24)
            self.assertCountEqual(arcs(final, "sorted"), arcs(final, "arcs"))
            self.assertEqual(arcs(final, "sorted"), arcs(final, "chosen"))
            for score in ("joins 10", "contour 0 10", "contour 1 10"):
                self.assertIn("U1 " + score, final)
        # Earlier length orders score differently but both yield to the
        # same higher-scoring along-contour order.
        for lines, score in ((self.native, 8), (self.worker, 9)):
            early = before_last(lines, "U1 10 clipper ")
            self.assertEqual(early.count(f"U1 joins {score}"), 7)
            self.assertEqual(early.count("U1 contour 0 10"), 7)
        native, worker = map(last_fill, (self.native, self.worker))
        # Compare every scaled coordinate and input arc length bit for bit.
        self.assertEqual(before_last(native, "U1 sorted "), before_last(worker, "U1 sorted "))
        lengths = [item.split(":")[1] for item in arcs(native, "sorted")]
        self.assertEqual(lengths, [item.split(":")[1] for item in arcs(worker, "sorted")])
        self.assertNotEqual(arcs(native, "sorted"), arcs(worker, "sorted"))

    def test_swapping_one_pair_reproduces_blocked_connections(self):
        native, swap, worker = map(last_fill, (self.native, self.swap, self.worker))
        self.assertEqual(before_last(self.native, "U1 chosen "), before_last(self.swap, "U1 chosen "))
        tied = "414f9fbee23f0ea0"
        order = arcs(native, "chosen")
        i, j = order.index(f"16:{tied}"), order.index(f"12:{tied}")
        self.assertLess(i, j)
        order[i], order[j] = order[j], order[i]
        self.assertEqual(arcs(swap, "chosen"), order)
        self.assertIn("U1 take 16 20", native)
        self.assertIn("U1 hook 1 0", native)
        for lines in (worker, swap):
            self.assertIn("U1 take 12 16", lines)
            self.assertIn("U1 hook 1 1", lines)
        self.assertEqual(swap[-3:], worker[-3:])
        self.assertEqual(worker[-3], "U1 10 connected 2")
        self.assertNotEqual(native[-2:], worker[-2:])

    def test_candidate_matches_complete_native_exports_twice(self):
        for name in (*u1.NATIVE, *previous.NATIVE):
            directory = "native" if name in u1.NATIVE else "channel"
            data = (self.root / directory / f"{name}.gcode").read_bytes()
            for variant in ("candidate", "repeat"):
                with self.subTest(name=name, variant=variant):
                    result = self.browser[variant][name]
                    self.assertEqual(result["log"], [])
                    text = result["gcode"]
                    self.assertEqual(previous.normalized(text), previous.normalized(data.decode()))
                    if name in u1.NATIVE:
                        report = u1.compare(u1.inspect(data), u1.inspect(text.encode()), name)
                        self.assertEqual(report["status"], "match")
                    else:
                        plan = previous.channel_plan(text, previous.NATIVE[name])
                        self.assertEqual(len(plan.commands), 3532)
                        self.assertEqual(plan.identity()["moves"], 3022)
