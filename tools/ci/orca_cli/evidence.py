"""Opt-in regression check: require the observed disagreement, not a waiver."""

import hashlib
import json
import os
import unittest
from pathlib import Path

from engines.orca.native import verify
from tools.ci.orca_cli import compare


class ReleaseExport(unittest.TestCase):
    def test_only_three_project_vectors_differ(self):
        root = Path(os.environ["ORCA_CLI"])
        native = compare.read(root / "original.json", verify.SETTINGS, "native")
        cli = compare.read(root / "u1.json", compare.CLI, "CLI")
        report = compare.compare(native, cli)
        self.assertEqual(report["equal"], 787)
        self.assertEqual(report["nativeOnly"], [])
        self.assertEqual(report["cliOnly"], [])

        # One filament: each nozzle has one same-to-same purge entry.
        expected = {
            "nozzle_volume_type": ["Standard"] * 4,
            "flush_multiplier": ["0.3", "1", "1", "1"],
            "flush_volumes_matrix": ["0"] * 4,
        }
        self.assertEqual(report["changed"].keys(), expected.keys())
        # A byte-accounting control, never a substitute for the CLI file above.
        # Match ConfigBase::save_to_json: sorted keys, literal UTF-8, tab, LF.
        adjusted = json.dumps(
            native | expected, ensure_ascii=False, sort_keys=True, indent="\t"
        )
        self.assertEqual(
            hashlib.sha256((adjusted + "\n").encode()).hexdigest(), compare.CLI
        )
