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
PLACER = {
    "_ZN6Slic3r5Seams6Placer10get_paramsEv",
    "_ZN6Slic3r5Seams6Placer4initEv",
    "_ZNK6Slic3r5Seams6Placer10place_seamEv",
}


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
                patch.object(link, "compile_units") as compile_units:
            with self.assertRaisesRegex(ValueError, "#174"):
                link.report()
            compile_units.assert_not_called()

    def test_seams_reject_motion_drift_before_compilation(self):
        with patch.object(link, "BASELINE", hashlib.sha256(b"").hexdigest()), \
                patch.object(link, "baseline", return_value=(ROOT, [], set())), \
                patch.object(link, "extend", return_value=([], set())) as extend:
            with self.assertRaisesRegex(ValueError, "#177"):
                link.report()
            extend.assert_called_once_with(ROOT, [], set(), "motion", link.MOTION, link.check_motion)

    def test_compiles_distinct_upstream_units_with_the_existing_flags_only(self):
        self.assertEqual(link.FIND_REPLACE, ("GCode/FindReplace",))
        units = link.MOTION + link.SEAMS + link.FIND_REPLACE
        with patch.object(subprocess, "run") as run, patch.object(link, "object_hash"):
            objects = link.compile_units(units)
        self.assertEqual(len(set(objects)), 15 + 13 + 1)
        self.assertEqual(len(objects), run.call_count)
        for invocation, unit, obj in zip(run.call_args_list, units, objects):
            self.assertEqual(invocation.args[0], [
                "em++", "@flags", "-c", Path("src/libslic3r") / f"{unit}.cpp", "-o", obj
            ])
            self.assertEqual(obj.parent, link.PROBE)
            self.assertTrue(invocation.kwargs["check"])

    def test_strict_link_extends_the_whole_baseline_and_reports_deltas(self):
        before = {OUTPUT, "motion"}
        after = {OUTPUT, "new_dependency"}
        compiled = [link.PROBE / "motion.o"]
        objects = [Path("print/Print.o"), link.GENERATOR_OBJECT, *link.IO_OBJECTS]
        with patch.object(link, "compile_units", return_value=compiled), \
                patch.object(link, "probe", return_value=after) as probe, \
                patch.object(subprocess, "check_output", return_value="motion\n"), \
                patch.object(link, "check_motion") as check, \
                patch.object(link, "inventory") as inventory:
            result = link.extend(ROOT, objects, before, "motion", link.MOTION, check)
        self.assertEqual(result, (objects + compiled, after))
        probe.assert_called_once_with(ROOT, objects + compiled)
        check.assert_called_once_with(before, after, {"motion"})
        self.assertEqual([call.args[1] for call in inventory.call_args_list],
                         [{"motion"}, {"new_dependency"}, after])

    def test_find_replace_rejects_seam_drift_before_compilation(self):
        base = [Path("Print.o"), Path("GCode.o")]
        motion = base + [Path("SeamScarf.o")]
        before = PLACER | {OUTPUT}
        first = hashlib.sha256(b"").hexdigest()
        second = hashlib.sha256(f"Verified #174 baseline sha256={first}\n".encode()).hexdigest()
        with patch.object(link, "BASELINE", first), patch.object(link, "MOTION_BASELINE", second), \
                patch.object(link, "baseline", return_value=(ROOT, base, {"motion"})), \
                patch.object(link, "extend", return_value=(motion, before)) as extend, \
                self.assertRaisesRegex(ValueError, "#185"):
            link.report()
        self.assertEqual(extend.call_count, 2)
        extend.assert_called_with(ROOT, motion, before, "seams", link.SEAMS, link.check_seams)

    def test_sixth_link_extends_the_verified_seam_link_with_the_same_root(self):
        control = io.StringIO()
        pins = {}
        for number, name in ((174, "BASELINE"), (177, "MOTION_BASELINE"), (185, "SEAM_BASELINE")):
            pins[name] = hashlib.sha256(control.getvalue().encode()).hexdigest()
            control.write(f"Verified #{number} baseline sha256={pins[name]}\n")
        motion = [Path("Print.o"), Path("GCode.o"), Path("SeamScarf.o")]
        seams = motion + [Path("SeamPlacer.o")]
        remaining = {OUTPUT, "unresolved"}
        with patch.multiple(link, **pins), \
                patch.object(link, "baseline", return_value=(ROOT, [], set())), \
                patch.object(link, "extend", side_effect=[(motion, PLACER), (seams, remaining), None]) as extend, \
                redirect_stdout(io.StringIO()):
            link.report()
        self.assertEqual(extend.call_count, 3)
        extend.assert_called_with(ROOT, seams, remaining, "find/replace", link.FIND_REPLACE, link.check_find_replace)

    def test_find_replace_requires_exact_constructor_and_layer_only(self):
        first = "_ZN6Slic3r16GCodeFindReplaceC1ERK5Value"
        second = "_ZN6Slic3r16GCodeFindReplaceC2ERK5Value"
        layer = "_ZN6Slic3r16GCodeFindReplace13process_layerERK5Value"
        definitions = {first, second, layer}
        remaining = {OUTPUT, "clock", "storage"}
        for ctor in (first, second):
            link.check_find_replace(remaining | {ctor, layer}, remaining, definitions)
        before = remaining | {second, layer}
        for args in (
            (before | {first}, remaining, definitions),
            (before - {layer}, remaining, definitions),
            (before, remaining, definitions - {second}),
            (before, remaining, (definitions - {layer}) | {layer + "i"}),
            (before, remaining, definitions | {OUTPUT}),
            (before, remaining | {layer}, definitions),
            (before, remaining | {"new_dependency"}, definitions),
            (before, (remaining - {"storage"}) | {"unexpected"}, definitions),
        ):
            with patch.object(link, "inventory"), self.assertRaises(ValueError):
                link.check_find_replace(*args)

    def test_only_three_exact_seam_definitions_may_resolve_without_new_dependencies(self):
        remaining = {OUTPUT, "clock", "storage"}
        before = PLACER | remaining
        link.check_seams(before, remaining, PLACER | {"helper"})
        missing = "_ZN6Slic3r5Seams6Placer4initEv"
        wrong_signature = "_ZN6Slic3r5Seams6Placer4initEi"
        for args in (
            (before - {missing}, remaining, PLACER),
            (before | {wrong_signature}, remaining, PLACER),
            (before, remaining, (PLACER - {missing}) | {wrong_signature}),
            (before, remaining, PLACER | {OUTPUT}),
            (before, remaining | {missing}, PLACER),
            (before, (remaining - {"clock"}) | {"unexpected"}, PLACER),
            (before, remaining - {OUTPUT}, PLACER),
            (before, remaining | {"unexpected"}, PLACER),
        ):
            with patch.object(link, "inventory"), self.assertRaises(ValueError):
                link.check_seams(*args)
