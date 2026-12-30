"""Synthetic SDK deliveries; the pinned controls still need the browser."""

import json
import unittest
from importlib import import_module

from tools.ci.tests.compare_orca_u1_test import control

diagnostics = import_module("engines.orca-adapter.diagnostics")


def sample(pair=False):
    gcode = control().decode().replace("PRINT_START", "PRINT_START\nM190 S55")
    if pair:
        gcode = gcode.replace("PRINT_END", "T1\nG1 X25 E1\nPRINT_END")
    slots = ["45", "55"] if pair else ["45"]
    warning = {
        "op": "warning",
        "code": "orca.1000C001",
        "message": diagnostics.BED_TEXT + (" [0] [1]" if pair else " [0]"),
    }
    return {
        "gcode": gcode,
        "evidence": {"settings": json.dumps({"temperature_vitrification": slots})},
        "events": [warning],
    }


class Diagnostics(unittest.TestCase):
    def test_pair_requires_both_deposits_and_both_thresholds(self):
        row = sample(pair=True)
        trigger = diagnostics.compare("pair", row, row)["bedTrigger"]
        self.assertEqual(trigger["affectedSlots"], ["0", "1"])
        for old, new in (("G1 X25 E1", "G1 E1"), ("M190 S55", "M190 S54")):
            changed = row | {"gcode": row["gcode"].replace(old, new)}
            with self.subTest(old=old), self.assertRaises(ValueError):
                diagnostics.compare("pair", changed, changed)

    def test_identical_codes_are_not_sufficient_on_either_download(self):
        row = sample()
        warning = row["events"][0]
        observed = diagnostics.compare("original", row, row)
        self.assertEqual(observed["warnings"], [warning])
        for events in (
            [],
            [warning, warning],
            [warning | {"message": diagnostics.BED_TEXT}],
            [warning | {"message": "changed [0]"}],
            [warning | {"message": diagnostics.BED_TEXT + " [1]"}],
        ):
            changed = row | {"events": events}
            for runs in ((row, changed), (changed, row)):
                with self.assertRaisesRegex(ValueError, "SDK warning"):
                    diagnostics.compare("original", *runs)

    def test_other_machine_does_not_inherit_u1_trigger(self):
        row = {"events": []}
        self.assertIsNone(diagnostics.compare("second", row, row)["bedTrigger"])
        with self.assertRaisesRegex(ValueError, "SDK warning"):
            diagnostics.compare("second", row, sample())
