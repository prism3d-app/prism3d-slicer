import hashlib
import io
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from engines.prusaslicer.wasm import export_link as link


ROOT = "_ZN6Slic3r5Print12export_gcodeEv"
GENERATOR = "_ZN6Slic3r14GCodeGenerator9do_exportEv"
WRITER = "_ZNK6Slic3r11GCodeWriter9postambleEv"
READER = "_ZN6Slic3r11GCodeReader19parse_line_internalEv"
OUTPUT = "_ZN6Slic3r14prism3d_outputEPKc"


class ExportLink(unittest.TestCase):
    def test_unique_external_text_symbol(self):
        line = f"00000001 T {ROOT}\n"
        self.assertEqual(link.export_root(f"         U {ROOT}\n" + line), ROOT)
        for invalid in ("", f"00000001 D {ROOT}", line + line):
            with self.assertRaises(ValueError):
                link.export_root(invalid)

    def test_count_unique_mangled_names_not_calls_or_short_labels(self):
        diagnostics = (
            f"wasm-ld: error: print/Print.o: undefined symbol: {GENERATOR}\n"
            f"wasm-ld: error: print/Print.o: undefined symbol: {GENERATOR}\n"
            f"wasm-ld: error: /tmp/GCode.o: undefined symbol: {WRITER}\n"
            "em++: error: '/emsdk/upstream/bin/wasm-ld -o probe.wasm' failed (returned 1)\n"
        )
        missing = link.missing_symbols(diagnostics)
        self.assertEqual(missing, {GENERATOR, WRITER})
        raw = f"{GENERATOR}\n{WRITER}\n".encode()
        report = io.StringIO()
        with patch.object(subprocess, "check_output", return_value=b"x()\nx(int)\n") as demangle:
            with redirect_stdout(report):
                link.inventory("probe", missing)
        self.assertEqual(demangle.call_args.kwargs["input"], raw)
        self.assertEqual(report.getvalue(), f"probe: 2 symbols sha256={hashlib.sha256(raw).hexdigest()}\n  x\n")

    def test_unrelated_errors_and_truncated_diagnostics_fail(self):
        missing = "wasm-ld: error: print/Print.o: undefined symbol: foo\n"
        for extra in (
            "wasm-ld: error: cannot open object",
            "wasm-ld: error: too many errors emitted",
            "wasm-ld: error: signature mismatch",
            "em++: error: compiler crashed",
        ):
            with self.assertRaises(ValueError):
                link.missing_symbols(missing + extra)
        with self.assertRaises(ValueError):
            link.missing_symbols("")
        with self.assertRaises(ValueError):
            link.missing_symbols("".join(missing.replace("foo", f"s{i}") for i in range(513)))

    def test_strict_link_requires_expected_failure_and_no_output(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(link, "PROBE", Path(tmp)):
            error = f"wasm-ld: error: print/Print.o: undefined symbol: {GENERATOR}\n"
            result = subprocess.CompletedProcess([], 1, "", error)
            with patch.object(subprocess, "run", return_value=result) as run:
                self.assertEqual(link.probe(ROOT, ["print/Print.o"]), {GENERATOR})
                self.assertEqual(run.call_args.args[0], [
                    "sh", "link-plan.sh", str(Path(tmp) / "unlinked.wasm"), "print/Print.o",
                    f"-Wl,--no-demangle,--export={ROOT}",
                ])
                for result.returncode in (0, 2, -9):
                    with self.assertRaises(ValueError):
                        link.probe(ROOT, [])
                result.returncode = 1
                (Path(tmp) / "unlinked.wasm").touch()
                with self.assertRaises(ValueError):
                    link.probe(ROOT, [])

    def test_require_generator_output_hook_and_both_reader_writer_transitions(self):
        initial = {GENERATOR}
        generator = {WRITER, READER, OUTPUT}
        final = {OUTPUT, "other"}
        link.check_stages(initial, generator, final)
        for stages in (
            (set(), generator, final),
            (initial, initial | generator, final),
            (initial, generator, final - {OUTPUT}),
            (initial, generator - {READER}, final),
            (initial, generator, final | {WRITER}),
        ):
            with self.assertRaises(ValueError):
                link.check_stages(*stages)

    def test_motion_only_credits_exact_new_definitions_and_requires_net_reduction(self):
        definitions = {f"method{i}" for i in range(50)}
        before = definitions | {OUTPUT, "clock"}
        after = {OUTPUT, "clock", "new_dependency"}
        link.check_motion(before, after, definitions)
        for invalid in (
            (after, definitions - {"method1"}),
            (after | {"method1"}, definitions),
            (after | {"method1"}, definitions - {"method1"}),
            (after | {f"extra{i}" for i in range(50)}, definitions),
            (after - {OUTPUT}, definitions | {OUTPUT}),
        ):
            with self.assertRaises(ValueError):
                link.check_motion(before, *invalid)

    def test_motion_rejects_baseline_drift_before_compilation(self):
        with patch.object(link, "baseline", return_value=(ROOT, [], set())), \
                patch.object(link, "compile_motion") as compile_motion:
            with self.assertRaisesRegex(ValueError, "#174"):
                link.report()
            compile_motion.assert_not_called()

    def test_compiles_real_motion_units_with_the_existing_flags_only(self):
        with patch.object(subprocess, "run") as run, patch.object(link, "object_hash"):
            objects = link.compile_motion()
        self.assertEqual(len(set(objects)), 15)
        self.assertEqual(len(objects), run.call_count)
        for invocation, unit, obj in zip(run.call_args_list, link.MOTION, objects):
            self.assertEqual(invocation.args[0], [
                "em++", "@flags", "-c", Path("src/libslic3r") / f"{unit}.cpp", "-o", obj
            ])
            self.assertEqual(obj.parent, link.PROBE)
            self.assertTrue(invocation.kwargs["check"])

    def test_fourth_strict_link_extends_the_whole_baseline_and_reports_deltas(self):
        before = {OUTPUT, "motion"}
        after = {OUTPUT, "new_dependency"}
        compiled = [link.PROBE / "motion.o"]
        objects = [Path("print/Print.o"), link.GENERATOR_OBJECT, *link.IO_OBJECTS]
        with patch.object(link, "BASELINE", hashlib.sha256(b"").hexdigest()), \
                patch.object(link, "baseline", return_value=(ROOT, objects, before)), \
                patch.object(link, "compile_motion", return_value=compiled), \
                patch.object(link, "probe", return_value=after) as probe, \
                patch.object(subprocess, "check_output", return_value="motion\n"), \
                patch.object(link, "check_motion") as check, \
                patch.object(link, "inventory") as inventory, redirect_stdout(io.StringIO()):
            link.report()
        probe.assert_called_once_with(ROOT, objects + compiled)
        check.assert_called_once_with(before, after, {"motion"})
        self.assertEqual([call.args[1] for call in inventory.call_args_list],
                         [{"motion"}, {"new_dependency"}, after])
