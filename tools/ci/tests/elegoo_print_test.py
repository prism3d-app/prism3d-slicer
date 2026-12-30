"""Offline controls for the source-only ECC04 partial link. No vendor code."""

import io
import signal
import subprocess
import sys
import unittest
from contextlib import chdir, redirect_stdout
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import call, patch

build = import_module("engines.elegoo-slicer.print.build")
backup = build.backup
fixtures = import_module("engines.elegoo-slicer.fixtures")


def symbols():
    entries = [f"00000000 T Slic3r::{name}()" for name in build.ENTRIES]
    missing = [f"         U Slic3r::{name}()" for name in build.BACKUP]
    return "\n".join(["00000000 T main", *entries, *missing])


def calls():
    return "\n".join(
        f"00 R_AARCH64_CALL26 Slic3r::{name}()"
        for name in (
            "save_object_mesh",
            "save_object_mesh",
            "delete_object_mesh",
            "remove_backup",
        )
    )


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
            "Slic3r::_BBS_Backup_Manager::get",
            "sentry_init",
        ):
            for kind in ("U", "T"):
                with self.subTest(name=name, kind=kind), self.assertRaises(ValueError):
                    build.inspect_symbols(symbols() + f"\n  {kind} {name}()")

    def test_backup_boundaries_need_live_relocations_and_unresolved_symbols(self):
        for relocations in (
            calls().replace("CALL26", "ABS64"),
            calls().replace("save_object_mesh", "other", 1),
            calls() + "\n00 R_AARCH64_CALL26 Slic3r::delete_object_mesh()",
            calls() + "\n00 R_AARCH64_CALL26 Slic3r::_BBS_Backup_Manager::get()",
        ):
            with (
                redirect_stdout(io.StringIO()),
                self.assertRaises(ValueError),
            ):
                build.check_calls(relocations, build.BACKUP)

    def test_only_hooks_can_leave_the_inventory(self):
        hooks = [f"Slic3r::{name}()" for name in build.BACKUP]
        original = [*hooks, "Slic3r::Layer::slice()"]
        expected = ["Slic3r::Layer::slice()", "abort"]
        build.check_isolation(original, expected)
        build.check_isolation([*original, "abort"], expected)
        duplicates = ["Slic3r::Layer::~Layer()"] * 2
        build.check_isolation([*original, *duplicates], sorted(expected + duplicates))
        with self.assertRaises(ValueError):
            build.check_isolation(
                [*original, *duplicates], sorted(expected + duplicates[:1])
            )
        for bad in (["abort"], [*expected, "other"], [*expected, *hooks], expected[:1]):
            with self.assertRaises(ValueError):
                build.check_isolation(original, bad)
        with self.assertRaises(ValueError):
            build.check_isolation(original[1:], expected)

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

    def test_neither_changed_control_digest_can_reach_the_guard_build(self):
        with (
            patch.object(build, "inspect_object", return_value=[]),
            patch.object(subprocess, "run"),
            patch.object(backup, "build_isolated") as second,
            redirect_stdout(io.StringIO()) as output,
        ):
            for hashes in ((build.CONTROL, "wrong"), ("wrong", build.INVENTORY)):
                with (
                    patch.object(build, "digests", return_value=hashes),
                    self.assertRaisesRegex(ValueError, "unreviewed"),
                ):
                    build.main()
            second.assert_not_called()
        self.assertNotIn("Proposed", output.getvalue())

    def test_only_build_and_static_inspection_before_printing_proposal(self):
        output = self.enterContext(redirect_stdout(io.StringIO()))
        build.OBJECT.parent.mkdir()
        build.OBJECT.write_bytes(b"not executable")
        build.ISOLATED.write_bytes(b"second object")
        unresolved = sorted(f"Slic3r::{name}()" for name in build.BACKUP)
        control, inventory = build.digests(build.OBJECT, unresolved)
        header = "Type: REL (Relocatable file)\nMachine: AArch64"
        refusal = "Slic3r::refuse_desktop_backup()"
        with (
            patch.object(build, "CONTROL", control),
            patch.object(build, "INVENTORY", inventory),
            patch.object(backup, "build_isolated") as second,
            patch.object(subprocess, "run") as run,
            patch.object(subprocess, "check_output") as inspect,
        ):
            inspect.side_effect = [
                header,
                symbols(),
                calls(),
                header,
                symbols().replace(" U ", " T ") + f"\n00 T {refusal}\n  U abort",
                calls() + f"\n00 R_AARCH64_CALL26 {refusal}" * 2,
            ]
            build.main()
        second.assert_called_once_with()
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
                call([tool, flag, path], text=True)
                for path in (build.OBJECT, build.ISOLATED)
                for tool, flag in (("readelf", "-h"), ("nm", "-C"), ("objdump", "-rC"))
            ],
        )
        self.assertIn("NO-GO", output.getvalue())
        self.assertIn("refuse_desktop_backup: 2 retained call sites", output.getvalue())
        self.assertIn(
            fixtures.digest(b"not executable") + "  carbon.o", output.getvalue()
        )
        self.assertIn(
            fixtures.digest(b"second object") + "  isolated.o", output.getvalue()
        )


class BackupIsolation(unittest.TestCase):
    def test_only_one_active_call_changes_and_delete_comment_survives(self):
        call = "add_object_mesh(object)"
        line = f"    {backup.MANAGER}{call};\n"
        guard = "    if (inactive) return;\n"
        comment = "    // _BBS_Backup_Manager::get().remove_object_mesh(object);\n"
        self.assertEqual(
            backup.isolate(guard + line + comment, call),
            guard + "    refuse_desktop_backup();\n" + comment,
        )
        for bad in (comment, line * 2, line + backup.MANAGER + "other();"):
            with self.assertRaises(ValueError):
                backup.isolate(bad, call)

    def test_section_pin_covers_the_guards_and_delete_body(self):
        body = "void save()\n{ guard(); }\nvoid erase()\n{}\n"
        source = f"\n{body}\nvoid stop()\n"
        digest = fixtures.digest(body.encode())
        self.assertEqual(backup.section(source, "save()", "stop()", digest), body)
        for bad in (
            source * 2,
            source.replace("guard();", ""),
            source.replace("{}", "{work();}"),
        ):
            with self.assertRaises(ValueError):
                backup.section(bad, "save()", "stop()", digest)

    def test_core_dumps_must_be_disabled_before_compiling_harness(self):
        with (
            patch.object(backup.resource, "getrlimit", return_value=(0, 1)),
            patch.object(subprocess, "run") as run,
            self.assertRaisesRegex(ValueError, "core dumps"),
        ):
            backup.test_guards()
        run.assert_not_called()

    def test_wrong_signal_or_unexpected_return_refuses_the_build(self):
        for status in (0, 1, -signal.SIGSEGV):
            with (
                patch.object(backup.resource, "getrlimit", return_value=(0, 0)),
                patch.object(subprocess, "run") as run,
                self.assertRaisesRegex(ValueError, "save: expected"),
            ):
                run.side_effect = [
                    subprocess.CompletedProcess([], code) for code in [0] * 6 + [status]
                ]
                backup.test_guards()
