"""Opt-in regression: require the exact release disagreements, not just a failure."""

import json
import os
import unittest
from pathlib import Path

from tools.ci import compare_orca_u1 as u1
from tools.ci.compare_orca_u1_candidate import evidence as prior
from tools.ci.orca_cli import compare
from tools.ci.orca_cli.candidate import report

PAIR = "165842ee4bca8a501a888e6046002f2ab4633e9738c12b4ff50d2fc61fa8325b"
PAIR_CLI = "bd2f072dbcb8e1503822e2738b11832f4f85448b12ec96b28c4dd6bfdfe9b519"


class InitializedWorker(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(os.environ["ORCA_CLI"])
        cls.workers = json.loads((cls.root / "worker.json").read_bytes())

    def test_control_matches_frozen_native_and_only_three_config_lines_change(self):
        for name in report.RELEASE:
            with self.subTest(name=name):
                folder = "native" if name in u1.NATIVE else "channel"
                native = (self.root / folder / f"{name}.gcode").read_bytes().decode()
                # #64 occupies the instrumented slot in this browser run.
                control = prior.normalized(self.workers["instrumented"][name]["gcode"])
                self.assertEqual(control, prior.normalized(native))
                stock = self.workers["stock"][name]["gcode"]
                if name in u1.NATIVE:
                    self.assertEqual(
                        u1.inspect(stock.encode()).identity()["commands"],
                        u1.BLOCKED_WASM[name],
                    )
                else:
                    prior.channel_plan(native, prior.NATIVE[name])
                    prior.channel_plan(stock, prior.BLOCKED[name])

                current = prior.normalized(self.workers["candidate"][name]["gcode"])
                changes = [
                    (a, b) for a, b in zip(control, current, strict=True) if a != b
                ]
                self.assertEqual(len(changes), 3)
                for (before, after), key in zip(
                    changes,
                    ("flush_multiplier", "flush_volumes_matrix", "nozzle_volume_type"),
                    strict=True,
                ):
                    self.assertTrue(before.startswith(f"; {key} = "))
                    self.assertTrue(after.startswith(f"; {key} = "))

    def test_release_settings_and_warnings_agree_but_toolpaths_do_not(self):
        for name in report.RELEASE:
            cli = json.loads((self.root / f"{name}.cli.json").read_bytes())
            worker = self.workers["candidate"][name]
            repeat = self.workers["repeat"][name]
            with self.subTest(name=name):
                self.assertEqual(
                    prior.normalized(worker["gcode"]), prior.normalized(repeat["gcode"])
                )
                result = report.compare_slice(name, cli, worker)
                self.assertEqual(report.compare_slice(name, cli, repeat), result)
                self.assertTrue(result["quiet"])
                self.assertTrue(result["settingsEqual"])
                self.assertTrue(result["effectiveEqual"])
                self.assertEqual(result["status"], "blocked")
                for key in ("wipes", "tools", "temperatures", "travel"):
                    self.assertEqual(result["cli"][key], result["wasm"][key])
                if name in u1.NATIVE:
                    self.check_box(result, cli["gcode"], worker["gcode"])
                else:
                    self.check_channel(result, name)

    def check_box(self, result, cli, worker):
        self.assertEqual(result["first"]["index"], 232)
        self.assertIsNone(result["firstPath"])
        self.assertEqual(
            [layer["layer"] for layer in result["layers"]], list(range(2, 16))
        )
        lines = zip(prior.normalized(cli), prior.normalized(worker), strict=True)
        self.assertEqual(
            [(a, b) for a, b in lines if a != b], [("G1 F9741.909", "G1 F9741.91")] * 14
        )

    def check_channel(self, result, name):
        first, path, layers, moves = {
            "south": (392, 1008, list(range(4, 12)), 3014),
            "west": (133, 722, [3, 10, 11, 13], 3015),
        }[name]
        self.assertEqual(result["first"]["index"], first)
        self.assertEqual(result["firstPath"]["native"]["index"], path)
        self.assertEqual([d["layer"] for d in result["layers"] if d["xyz"]], layers)
        self.assertEqual(result["cli"]["moves"], moves)
        self.assertEqual(result["wasm"]["moves"], 3022)
        self.assertEqual(
            result["cli"]["estimates"] == result["wasm"]["estimates"], name == "south"
        )

    def test_pair_has_matching_purges_but_short_mixed_metadata(self):
        native = compare.read(self.root / "pair.json", PAIR, "pair")
        cli = compare.read(self.root / "pair.cli.json", PAIR_CLI, "CLI pair")
        delta = compare.compare(native, cli)
        self.assertEqual(delta["equal"], 783)
        self.assertEqual(delta["nativeOnly"], [])
        self.assertEqual(delta["cliOnly"], [])
        self.assertEqual(
            set(delta["changed"]),
            {
                "filament_is_mixed",
                "filament_mixed_components",
                "filament_mixed_sublayer_ratios",
                "filament_mixed_gradient",
                "filament_mixed_gradient_range",
                "filament_mixed_gradient_curve",
                "filament_mixed_gradient_per_part",
            },
        )
        self.assertEqual(cli["filament_colour"], ["#F2754E", "#FFFFFF"])
        self.assertEqual(cli["flush_volumes_matrix"], ["0", "538", "309", "0"] * 4)
        compare.read(self.root / "resized.json", PAIR_CLI, "metadata control")

    def test_pair_initialized_before_fff_fill_matches_release(self):
        early = compare.read(self.root / "prepared-pair.json", PAIR_CLI, "early pair")
        cli = compare.read(self.root / "pair.cli.json", PAIR_CLI, "CLI pair")
        self.assertEqual(len(early), 790)
        self.assertEqual(early, cli)
