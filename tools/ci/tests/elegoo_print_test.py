"""Offline controls for the source-only ECC04 partial link. No vendor code."""

import io
import subprocess
import sys
import unittest
from contextlib import chdir, redirect_stdout
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import call, patch

build = import_module("engines.elegoo-slicer.print.build")
fixtures = import_module("engines.elegoo-slicer.fixtures")


def symbols():
    entries = [f"00000000 T Slic3r::{name}()" for name in build.ENTRIES]
    missing = [f"         U Slic3r::{name}()" for name in build.BACKUP]
    return "\n".join(["00000000 T main", *entries, *missing])


def calls():
    return "\n".join(f"00 R_AARCH64_CALL26 Slic3r::{name}()" for name in build.BACKUP)


class CarbonLink(unittest.TestCase):
    def setUp(self):
        self.enterContext(chdir(self.enterContext(TemporaryDirectory())))
        self.enterContext(patch.dict(sys.modules, fixtures=fixtures))
        self.enterContext(patch.object(build, "ROOT", Path(fixtures.__file__).parent))

    def test_reject_changed_box_before_configuring(self):
        with (
            patch.object(fixtures, "box", return_value=fixtures.box(116)),
            patch.object(subprocess, "run") as run,
            self.assertRaisesRegex(ValueError, "changed ECC04 box"),
        ):
            build.main()
        run.assert_not_called()

    def test_an_undefined_or_weak_entry_does_not_prove_a_lifecycle(self):
        for symbol in ("main", "Slic3r::Print::apply(", "Slic3r::Print::export_gcode("):
            original = " T " + symbol
            for kind in (" U ", " W "):
                with (
                    self.subTest(symbol=symbol, kind=kind),
                    self.assertRaises(ValueError),
                ):
                    build.inspect_symbols(symbols().replace(original, kind + symbol))

    def test_forbidden_definitions_and_unresolved_calls_both_block(self):
        for name in (
            "Slic3r::Model::read_from_step",
            "Slic3r::GUI::Plater::update",
            "wxWindow::Show",
            "Slic3r::PrinterNetworkInfo",
            "Slic3r::run_post_process_scripts",
            "sentry_init",
        ):
            for kind in ("U", "T"):
                with self.subTest(name=name, kind=kind), self.assertRaises(ValueError):
                    build.inspect_symbols(symbols() + f"\n  {kind} {name}()")

    def test_backup_boundaries_need_live_relocations_and_unresolved_symbols(self):
        for link, relocations in (
            (symbols().replace(" U ", " T "), calls()),
            (symbols(), calls().replace("CALL26", "ABS64")),
            (symbols(), calls().replace("save_object_mesh", "other")),
        ):
            with (
                redirect_stdout(io.StringIO()) as output,
                self.assertRaisesRegex(ValueError, "backup boundary"),
            ):
                build.report(link, relocations)
            self.assertNotIn("Proposed", output.getvalue())

    def test_no_proposal_on_link_failure_or_wrong_elf(self):
        output = self.enterContext(redirect_stdout(io.StringIO()))
        inspect = self.enterContext(patch.object(subprocess, "check_output"))
        run = self.enterContext(patch.object(subprocess, "run"))
        run.side_effect = [None, subprocess.CalledProcessError(1, "cmake")]
        with self.assertRaises(subprocess.CalledProcessError):
            build.main()
        inspect.assert_not_called()
        run.side_effect = None
        for header in (
            "Type: EXEC (Executable)\nMachine: AArch64",
            "Type: REL (Relocatable)\nMachine: x86",
        ):
            inspect.return_value = header
            with self.assertRaisesRegex(ValueError, "relocatable"):
                build.main()
        self.assertEqual(output.getvalue(), "")

    def test_only_build_and_static_inspection_before_printing_proposal(self):
        output = self.enterContext(redirect_stdout(io.StringIO()))
        build.OBJECT.parent.mkdir()
        build.OBJECT.write_bytes(b"not executable")
        with (
            patch.object(subprocess, "run") as run,
            patch.object(subprocess, "check_output") as inspect,
        ):
            inspect.side_effect = [
                "Type: REL (Relocatable file)\nMachine: AArch64",
                symbols(),
                calls(),
            ]
            build.main()
        self.assertEqual(Path("black.stl").read_bytes(), fixtures.box(124))
        self.assertEqual(
            run.call_args_list,
            [
                call(
                    ["cmake", "-GNinja", "-S", str(build.ROOT), "-B", "build"],
                    check=True,
                ),
                call(["cmake", "--build", "build", "-j1"], check=True),
            ],
        )
        self.assertEqual(
            inspect.call_args_list,
            [
                call(["readelf", "-h", build.OBJECT], text=True),
                call(["nm", "-gC", build.OBJECT], text=True),
                call(["objdump", "-rC", build.OBJECT], text=True),
            ],
        )
        self.assertIn("NO-GO", output.getvalue())
        self.assertIn(
            "Unresolved remove_backup: 1 retained call sites", output.getvalue()
        )
        self.assertIn(
            fixtures.digest(b"not executable") + "  carbon.o", output.getvalue()
        )
