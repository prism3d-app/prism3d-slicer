"""Opt-in #20 regression: two native factors and a separate worker candidate."""

import json
import os
import unittest
from pathlib import Path

from tools.ci.orca_cli.candidate import report
from tools.ci.orca_cli.channel.decisions import check_grid, check_west


class ChannelEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(os.environ["ORCA_CLI"])
        cls.workers = json.loads((cls.root / "geometry.json").read_bytes())
        cls.previous = json.loads((cls.root / "fused.json").read_bytes())["candidate"]

    def test_both_boxes_and_channels_match_release_twice(self):
        for name in report.RELEASE:
            cli = json.loads((self.root / f"{name}.cli.json").read_bytes())
            with self.subTest(name=name, slot="instrumented"):
                # The previous worker ran again in the control slot.
                self.assertEqual(
                    report.compare_slice(name, cli, self.workers["instrumented"][name]),
                    report.compare_slice(name, cli, self.previous[name]),
                )
            for slot in ("candidate", "repeat"):
                with self.subTest(name=name, slot=slot):
                    result = report.compare_slice(name, cli, self.workers[slot][name])
                    self.assertEqual(result["status"], "match")
                    self.assertEqual(result["cli"], result["wasm"])
                    self.assertIsNone(result["firstPath"])

    def matrix(self, name):
        cli = json.loads((self.root / f"{name}.cli.json").read_bytes())
        outputs = {}
        for variant in ("neither", "spacing", "clipping", "both"):
            base = self.root / "matrix" / variant / name
            self.assertEqual(
                base.with_suffix(".stl").read_bytes(),
                (self.root / "channel" / f"{name}.stl").read_bytes(),
            )
            self.assertEqual(
                base.with_suffix(".json").read_bytes(), cli["settings"].encode()
            )
            trace = base.with_suffix(".trace").read_text().splitlines()
            check_grid(trace, name, variant in ("spacing", "both"))
            if name == "west":
                check_west(trace, variant in ("clipping", "both"))
            text = base.with_suffix(".gcode").read_bytes().decode()
            outputs[variant] = report.normalized(text)
        self.assertEqual(
            outputs["neither"], report.normalized(self.previous[name]["gcode"])
        )
        self.assertEqual(outputs["both"], report.verified_release(name, cli))
        return outputs

    def test_south_needs_only_spacing(self):
        outputs = self.matrix("south")
        self.assertEqual(outputs["clipping"], outputs["neither"])
        self.assertEqual(outputs["spacing"], outputs["both"])

    def test_west_needs_both_changes(self):
        outputs = self.matrix("west")
        release = report.plan(outputs["both"])
        for variant, first, remaining, digest in (
            (
                "spacing",
                722,
                [3, 13],
                "88b0a925fcaa270ed9f56b7892c1cf38eeda937054cf65df847bd16bb24fea3c",
            ),
            (
                "clipping",
                1773,
                [10, 11],
                "faeb65e3d714525e784f47e1725aa68fe9bd0429d75220799f31271bd59eb882",
            ),
        ):
            with self.subTest(variant=variant):
                self.assertEqual(report.u1.digest(outputs[variant]), digest)
                layers, path = report.u1.layer_changes(
                    release, report.plan(outputs[variant])
                )
                self.assertEqual(path["native"]["index"], first)
                self.assertEqual([d["layer"] for d in layers if d["xyz"]], remaining)
