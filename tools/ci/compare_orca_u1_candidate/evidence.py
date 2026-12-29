"""Opt-in #20 experiment. Reproducing the west-facing failure is mandatory."""

import json
import os
import unittest
from pathlib import Path

from engines.orca.native import verify
from tools.ci import compare_orca_u1 as u1

# Entire channel exports, including estimates and comments. Replace only
# the generator timestamp. These are not alternative pins for the box gate.
NATIVE = {
    "south": "b5674f51081d05161cb0242ea2b5fd2cbfc3d77491e3ad05adcef18f9862df30",
    "west": "25ae2e973af40f1d636a5a2d82a4741b9245cd4d360776558e122defbaa2f80e",
}
BLOCKED = {
    "south": "1e3e37ca1add73d3f56af4fc02369f571da9f6bf712e83d2804bdad215e0041c",
    "west": "0b1a109b128b8625bc6b7902db3c4f7d2ce8db3a4cc39e8083e9caf504ca141e",
}


def normalized(text: str) -> list[str]:
    lines = text.split("\n")
    if len(lines) < 2 or not lines[1].startswith(u1.GENERATOR):
        raise ValueError("unexpected generator header")
    if not u1.TIMESTAMP.fullmatch(lines[1][len(u1.GENERATOR) :]):
        raise ValueError("unexpected generator timestamp")
    lines[1] = u1.GENERATOR + "<time>"
    return lines


def channel_plan(text: str, expected: str) -> u1.Plan:
    lines = normalized(text)
    if u1.digest(lines) != expected or u1.effective_config(lines) != u1.EFFECTIVE:
        raise ValueError("unexpected channel export")
    # Same layer heights and counts as the box, not the box's estimates.
    plan = u1.Plan([], [], [], u1.EFFECTIVE)
    u1.read_commands(plan, lines)
    u1.read_layers(plan.layers)
    return plan


class CandidateEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(os.environ["U1_CANDIDATE"])
        verify.verify(cls.root / "native")
        cls.browser = json.loads((cls.root / "browser.json").read_text())

    def output(self, variant, name):
        result = self.browser[variant][name]
        if variant != "instrumented":
            self.assertEqual(result["log"], [])
        return result["gcode"]

    def test_boxes_match_only_for_candidate(self):
        for name in u1.NATIVE:
            with self.subTest(placement=name):
                data = (self.root / "native" / f"{name}.gcode").read_bytes()
                native = u1.inspect(data)
                stock = u1.inspect(self.output("stock", name).encode())
                self.assertEqual(u1.inspect(self.output("instrumented", name).encode()), stock)
                refusal = u1.compare(native, stock, name)
                self.assertEqual(refusal["status"], "blocked")
                self.assertEqual(refusal["wasm"]["commands"], u1.BLOCKED_WASM[name])
                changed = [item["layer"] for item in refusal["layers"] if item["xyz"]]
                self.assertEqual(changed, [1, 2, 3, 11, 12, 13])
                for variant in ("candidate", "repeat"):
                    text = self.output(variant, name)
                    candidate = u1.inspect(text.encode())
                    self.assertEqual(u1.compare(native, candidate, name)["status"], "match")
                    self.assertEqual(candidate, native)
                    self.assertEqual(normalized(text), normalized(data.decode()))

    def test_three_regions_do_not_imply_three_initial_choices(self):
        for name, sizes in (("south", (2, 1, 2, 1, 1, 2, 1, 2)), ("west", (1,) * 8)):
            trace = self.browser["instrumented"][name]["log"]
            choices = [line.split()[1:3] for line in trace if line.startswith("U1 regions=")]
            self.assertEqual(choices, [["regions=3", f"queue={size}"] for size in sizes])

    def channel_controls(self, name):
        base = self.root / "channel" / name
        verify.check(base.with_suffix(".json").read_bytes(), verify.SETTINGS, name)
        native = channel_plan(base.with_suffix(".gcode").read_bytes().decode(), NATIVE[name])
        stock = channel_plan(self.output("stock", name), BLOCKED[name])
        self.assertEqual(channel_plan(self.output("instrumented", name), BLOCKED[name]), stock)
        return native, stock

    def test_south_channel_matches_only_for_candidate(self):
        native, stock = self.channel_controls("south")
        self.assertEqual(u1.first_command(native, stock)["index"], 110)
        for variant in ("candidate", "repeat"):
            self.assertEqual(channel_plan(self.output(variant, "south"), NATIVE["south"]), native)

    def test_west_channel_remains_blocked_even_for_candidate(self):
        native, stock = self.channel_controls("west")
        changes, path = u1.layer_changes(native, stock)
        self.assertEqual([item["layer"] for item in changes if item["xyz"]], [10, 11])
        self.assertEqual(path["native"]["index"], 1773)
        for variant in ("candidate", "repeat"):
            self.assertEqual(channel_plan(self.output(variant, "west"), BLOCKED["west"]), stock)
