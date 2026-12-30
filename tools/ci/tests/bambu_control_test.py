"""Synthetic reports for the pinned diagnostic, never a release reference."""

import io
import sys
import unittest
from contextlib import chdir, redirect_stdout
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

evidence = import_module("engines.bambu-studio.evidence")
compare = import_module("engines.bambu-studio.core.compare")
with patch.dict(sys.modules, {"evidence": evidence, "compare": compare}):
    verify = import_module("engines.bambu-studio.core.verify")
    sys.modules["verify"] = verify
    control = import_module("engines.bambu-studio.core.control")


class LockedLaunches(unittest.TestCase):
    def setUp(self):
        self.enterContext(chdir(self.enterContext(TemporaryDirectory())))
        self.enterContext(redirect_stdout(io.StringIO()))
        Path("build").mkdir()
        control.OBSERVER.write_bytes(b"synthetic")
        self.lock = Path("test.sha256")
        self.enterContext(patch.object(control, "LOCK", self.lock))
        self.capture = self.enterContext(patch.object(verify, "capture"))

    def test_no_fallback_or_proposal_when_lock_is_missing_wrong_or_ambiguous(self):
        with self.assertRaises(FileNotFoundError):
            control.run()
        correct = f"{verify.sha(b'synthetic')}  build/observer\n"
        for data in ("", "0" * 64 + "  build/observer", correct * 2, correct + "x"):
            self.lock.write_text(data)
            with self.assertRaisesRegex(ValueError, "Observer drift"):
                control.run()
        self.capture.assert_not_called()

    def test_writer_gate_must_pass_before_any_counterfactual(self):
        self.lock.write_text(f"{verify.sha(b'synthetic')}  build/observer\n")
        with (
            patch.object(verify, "read_settings", return_value=({}, b"")),
            patch.object(verify, "inspect_source", return_value={}) as inspect,
            self.assertRaisesRegex(ValueError, "Writer observer changed"),
        ):
            control.run()
        cases = [call.args[1] for call in inspect.call_args_list]
        self.assertEqual(cases, ["P1S", "H3C", "pair"])
        self.capture.assert_called_once()
        env = self.capture.call_args.kwargs["env"]
        self.assertEqual(env["BAMBU_ROUTE_CONTROL"], "writer")
        self.assertNotIn(control.REJECTED, evidence.PAIR_LANDMARKS)
        self.assertNotIn(control.REJECTED, evidence.COMMANDS.values())

    def test_check_again_before_each_fixed_launch(self):
        self.lock.write_text(f"{verify.sha(b'synthetic')}  build/observer\n")
        control.launch("writer")
        control.OBSERVER.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "Observer drift"):
            control.launch("zero")
        self.capture.assert_called_once()


class Observations(unittest.TestCase):
    def test_compare_every_command_without_admitting_a_changed_stream(self):
        extrusion = b"G1 X1 Y2 E.1"
        lines = [extrusion] * 1225
        for change in range(2, 7):
            lines.extend([
                f"M620 Q{change}".encode(), f"M620 O{change}".encode(),
                b"G1 X1 Y3", extrusion,
            ])
        commands = b"\n".join(lines)
        subset = verify.sha(b"\n".join([extrusion] * 1230))
        with (
            patch.object(evidence, "PAIR_XY_E", subset),
            patch.object(control, "REJECTED", verify.sha(commands)),
            redirect_stdout(io.StringIO()),
        ):
            trace = control.compare_stream(commands, "zero")
            self.assertTrue(trace["matchesRejectedRelease"])
            self.assertFalse(trace["matchesReviewedRelease"])
            self.assertFalse(trace["matchesSource"])
            changed = control.compare_stream(commands + b"\nM73 P1", "zero")
            self.assertFalse(changed["matchesRejectedRelease"])
            with self.assertRaisesRegex(ValueError, "Cannot align"):
                control.compare_stream(commands + b"\n" + extrusion, "zero")
            with self.assertRaisesRegex(ValueError, "Macro changed X"):
                control.compare_stream(
                    commands.replace(b"M620 Q2", b"M620 Q2\nG1 X3"), "zero"
                )

    def test_fixed_input_and_actual_position_are_both_required(self):
        lines = [
            f"H3C position Q{q} writerX=17 seedX={x} parsed={x},265"
            for q, x in enumerate((128, 146, 128, 146, 128), 2)
        ]
        control.check_positions(lines, "centers")
        for mode in ("zero", "writer"):
            with self.assertRaisesRegex(ValueError, "Seed"):
                control.check_positions(lines, mode)
        lines[0] = lines[0].replace("128,265", "17,265")
        with self.assertRaisesRegex(ValueError, "Seed"):
            control.check_positions(lines, "centers")

    def test_grid_coordinates_use_origin_and_not_just_waypoint_count(self):
        logs = [f"H3C route Q{q} origin=128,132 -1000000,100000" for q in range(2, 7)]
        routes = [{"change": q, "approachXY": [["X118", "Y133"]]} for q in range(2, 7)]
        control.check_routes(logs, routes)
        logs[2] = logs[2].replace("128,132", "128.001,132")
        with self.assertRaisesRegex(ValueError, "Planner XY"):
            control.check_routes(logs, routes)
        with self.assertRaisesRegex(ValueError, "Missing planner paths"):
            control.check_routes(logs[:-1], routes)

    def test_duration_and_target_are_recalculated_at_float_precision(self):
        row = (
            "H3C cooling last=0 next=0 coolId=1 nominalId=5 heatId=4 "
            "lower=2,1 selected=3,59.75 free=70 start=60 duration=58.75 "
            "rate=0.800000012 current=220 floor=0 cool=173 target=210"
        )
        control.check_cooling(row)
        with self.assertRaisesRegex(ValueError, "Move time"):
            control.check_cooling(row.replace("59.75", "59.74"))
        with self.assertRaisesRegex(ValueError, "cooling drift"):
            control.check_cooling(row.replace("cool=173", "cool=174"))
        records = [
            row.replace("last=0 next=0", f"last={i % 2} next={i % 2}")
            .replace("coolId=1", f"coolId={10*i+1}")
            .replace("heatId=4", f"heatId={10*i+4}")
            for i in (0, 2, 1, 3)
        ]
        events = [{"phase": "W", "filament": 1, "target": 220}]
        for filament in (0, 1, 0, 1):
            events.extend([
                {"phase": "C", "filament": filament, "target": 173},
                {"phase": "W", "filament": filament, "target": 210},
            ])
        events.append({"phase": "C", "filament": 0, "target": 0})
        control.check_heaters(records, events)
        events[3]["target"] = 174
        with self.assertRaisesRegex(ValueError, "Heater events"):
            control.check_heaters(records, events)

    def test_process_move_count_is_variable_only_for_changed_controls(self):
        self.enterContext(chdir(self.enterContext(TemporaryDirectory())))
        expected = "Invalid T command (T65535).\npair moves: 1676 warnings: []\n"
        Path("expected").write_text(expected)
        changed = expected.replace("1676", "1671").encode()
        control.split_log(changed, "zero")
        with self.assertRaisesRegex(ValueError, "diagnostic drift"):
            control.split_log(changed, "writer")
        with self.assertRaisesRegex(ValueError, "diagnostic drift"):
            control.split_log(changed.replace(b"T65535", b"T1"), "zero")
