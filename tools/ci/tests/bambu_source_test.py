"""Fresh source launches and complete member comparison, without Docker."""

import io
import json
import subprocess
import sys
import unittest
from contextlib import chdir, redirect_stderr
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

evidence = import_module("engines.bambu-studio.evidence")
compare = import_module("engines.bambu-studio.core.compare")
with patch.dict(sys.modules, {"evidence": evidence, "compare": compare}):
    verify = import_module("engines.bambu-studio.core.verify")


def model(day):
    return (
        f'<metadata name="CreationDate">{day}</metadata>'
        f'<metadata name="ModificationDate">{day}</metadata>'
    )


def part(number):
    return (
        '<part id="1" subtype="normal_part" '
        f'uuid="12345678-abcd-4000-8000-{number:012d}">'
    )


class SourceSeries(unittest.TestCase):
    def setUp(self):
        self.enterContext(chdir(self.enterContext(TemporaryDirectory())))
        self.log = self.enterContext(redirect_stderr(io.StringIO()))
        self.factory = {
            "pair": {
                "printer_model": "synthetic",
                "filament_ids": ["A", "B"],
                "extruder_offset": ["0x0"],
            },
            "pair_walls": [],
        }
        self.settings = (json.dumps(self.factory, sort_keys=True) + "\n").encode()
        self.enterContext(patch.object(verify, "SETTINGS", verify.sha(self.settings)))
        self.enterContext(patch.object(verify, "CASES", (("pair", "pair", "N10"),)))
        # Stand in for the separately tested archive admission and wall pins.
        self.plates = self.enterContext(
            patch.object(
                verify,
                "check_plate",
                side_effect=lambda *a, **kw: {"commands": evidence.SOURCE_PAIR},
            )
        )
        self.enterContext(patch.object(verify, "compare_walls", return_value=18))
        self.runs = 0

    def write_outputs(self, change):
        self.assertFalse(list(Path.cwd().glob("*.json")))
        self.assertFalse(Path("pair.gcode").exists())
        self.assertFalse(Path("pair.3mf").exists())
        self.runs += 1
        for key, value in self.factory.items():
            Path(key + ".json").write_text(json.dumps(value))
        members = {
            "3D/3dmodel.model": model(f"2026-12-0{self.runs}"),
            "Metadata/model_settings.config": part(self.runs) + part(10),
            "Metadata/project_settings.config": json.dumps(self.factory["pair"]),
            "Metadata/plate_1.json": "bounds",
            evidence.GCODE: "; header\nG1 X1",
        }
        change(self.runs, members)
        Path("pair.gcode").write_text(members[evidence.GCODE])
        with ZipFile("pair.3mf", "w") as archive:
            for name, data in members.items():
                archive.writestr(name, data)

    def series(self, change):
        def run():
            self.write_outputs(change)

        with patch.object(verify, "launch", side_effect=run):
            return verify.series()

    def test_fresh_complete_exports_keep_one_factory_handoff(self):
        self.assertEqual(self.series(lambda *_: None), self.settings)
        self.assertEqual(self.runs, 3)
        self.assertEqual(self.plates.call_count, 3)
        for call in self.plates.call_args_list:
            self.assertEqual(call.kwargs, {"from_core": True})
        reports = [
            json.loads(line.removeprefix("pair blocked "))
            for line in self.log.getvalue().splitlines()
            if line.startswith("pair blocked ")
        ]
        self.assertEqual(len({r["archiveSha256"] for r in reports}), 3)
        self.assertEqual(len({r["membersSha256"] for r in reports}), 1)
        self.assertTrue(all(not r["matchesReleaseCommands"] for r in reports))

    def test_last_launch_comment_drift_is_not_masked_by_same_commands(self):
        def change(n, members):
            if n == 3:
                members[evidence.GCODE] = "; changed\nG1 X1"

        with self.assertRaisesRegex(ValueError, "launch 3 pair.*plate_1.gcode"):
            self.series(change)

    def test_other_member_changes_are_fatal_even_outside_inspected_fields(self):
        def change(n, members):
            if n == 2:
                members["Metadata/plate_1.json"] = "different bounds"

        with self.assertRaisesRegex(ValueError, "launch 2 pair.*plate_1.json"):
            self.series(change)
        self.assertEqual(self.runs, 2)

    def test_do_not_silently_erase_duplicate_ids_or_bad_dates(self):
        for name, data in (
            ("Metadata/model_settings.config", part(1) * 2),
            ("Metadata/model_settings.config", part(1) + "bad"),
            ("3D/3dmodel.model", model("2026-02-30")),
            ("3D/3dmodel.model", model("2026-12-01").replace("01", "02", 1)),
        ):
            with self.subTest(data=data), self.assertRaises(ValueError):
                with TemporaryDirectory() as root, chdir(root):
                    self.series(lambda _, members: members.update({name: data}))

    def test_changed_settings_stop_before_any_further_archive_check(self):
        def change(n, _):
            if n == 2:
                Path("pair.json").write_text("{}")

        with self.assertRaisesRegex(ValueError, "settings drift"):
            self.series(change)
        self.assertEqual(self.plates.call_count, 1)

    def test_command_refusal_cannot_return_settings(self):
        self.plates.side_effect = ValueError("Unreviewed commands")
        with self.assertRaisesRegex(ValueError, "Unreviewed commands"):
            self.series(lambda *_: None)
        self.assertEqual(self.runs, 1)


class Launch(unittest.TestCase):
    def test_timeout_and_diagnostic_drift_are_not_retried(self):
        self.enterContext(chdir(self.enterContext(TemporaryDirectory())))
        self.enterContext(redirect_stderr(io.TextIOWrapper(io.BytesIO())))
        Path("expected").write_bytes(b"expected\n")

        def run(args, **kwargs):
            self.assertEqual(args, ["timeout", "-k", "2", "45", "build/factory"])
            kwargs["stdout"].write(b"[2026-12-01] [0xaaaa] expected\n")
            return subprocess.CompletedProcess(args, status)

        with patch.object(subprocess, "run", side_effect=run) as calls:
            status = 0
            verify.launch()
            status = 124
            with self.assertRaises(subprocess.CalledProcessError):
                verify.series()
            status = 0
            Path("expected").write_bytes(b"different\n")
            with self.assertRaisesRegex(ValueError, "diagnostic drift"):
                verify.series()
            self.assertEqual(calls.call_count, 3)
