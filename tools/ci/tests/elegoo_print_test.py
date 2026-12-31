"""Offline controls for the source-only ECC04 partial link. No vendor code."""

import io
import signal
import subprocess
import sys
import unittest
from collections import Counter
from contextlib import chdir, redirect_stdout
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import call, patch

build = import_module("engines.elegoo-slicer.print.build")
backup = build.backup
filters = build.filters
abi = filters.abi
geometry = build.geometry
extrusion = build.extrusion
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

    def test_neither_changed_isolated_digest_can_reach_the_filter_build(self):
        with (
            patch.object(build, "inspect_object", return_value=[]),
            patch.object(build, "check_isolation"),
            patch.object(subprocess, "run") as run,
            patch.object(backup, "build_isolated"),
            patch.object(build, "digests") as hashes,
            redirect_stdout(io.StringIO()) as output,
        ):
            for changed in (
                (build.ISOLATED_CONTROL, "wrong"),
                ("wrong", build.ISOLATED_INVENTORY),
            ):
                hashes.side_effect = [(build.CONTROL, build.INVENTORY), changed]
                with self.assertRaisesRegex(ValueError, "unreviewed isolated"):
                    build.main()
            self.assertNotIn("export_filters", str(run.call_args_list))
        self.assertNotIn("Proposed", output.getvalue())

    def test_only_build_and_static_inspection_of_both_controls(self):
        output = self.enterContext(redirect_stdout(io.StringIO()))
        build.OBJECT.parent.mkdir()
        build.OBJECT.write_bytes(b"not executable")
        build.ISOLATED.write_bytes(b"second object")
        unresolved = sorted(f"Slic3r::{name}()" for name in build.BACKUP)
        control, inventory = build.digests(build.OBJECT, unresolved)
        second_control, second_inventory = build.digests(build.ISOLATED, ["abort"])
        header = "Type: REL (Relocatable file)\nMachine: AArch64"
        refusal = "Slic3r::refuse_desktop_backup()"
        with (
            patch.object(build, "CONTROL", control),
            patch.object(build, "INVENTORY", inventory),
            patch.object(build, "ISOLATED_CONTROL", second_control),
            patch.object(build, "ISOLATED_INVENTORY", second_inventory),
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
            build.verify_controls()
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
        self.assertNotIn("Proposed", output.getvalue())

    def test_no_proposal_when_the_new_link_or_its_dependency_check_fails(self):
        with (
            patch.object(build, "verify_controls"),
            patch.object(build, "inspect_object", return_value=[]),
            patch.object(subprocess, "run") as run,
            patch.object(
                filters, "compare", side_effect=ValueError("drift")
            ) as compare,
            redirect_stdout(io.StringIO()) as output,
        ):
            run.side_effect = subprocess.CalledProcessError(1, "cmake")
            with self.assertRaises(subprocess.CalledProcessError):
                build.main()
            compare.assert_not_called()
            run.side_effect = None
            with self.assertRaisesRegex(ValueError, "drift"):
                build.main()
            compare.assert_called_once_with(build.ISOLATED, build.EXPORT)
        self.assertNotIn("Proposed", output.getvalue())

    def test_export_stage_inspects_but_never_loads_the_new_object(self):
        with (
            patch.object(build, "verify_controls") as verify,
            patch.object(subprocess, "run") as run,
            patch.object(build, "inspect_object", return_value=[]) as inspect,
            patch.object(filters, "compare") as compare,
            patch.object(
                build,
                "digests",
                return_value=(build.EXPORT_CONTROL, build.EXPORT_INVENTORY),
            ),
            redirect_stdout(io.StringIO()) as output,
        ):
            build.verify_export()
        verify.assert_called_once_with()
        run.assert_called_once_with(
            ["cmake", "--build", "build", "-j1", "--target", "export_filters"],
            check=True,
        )
        inspect.assert_called_once_with(
            build.EXPORT, build.GUARDED_ENTRIES, build.GUARDED_CALLS
        )
        compare.assert_called_once_with(build.ISOLATED, build.EXPORT)
        self.assertIn(build.EXPORT_CONTROL + "  export.o", output.getvalue())
        self.assertNotIn("Proposed", output.getvalue())

    def test_both_export_hashes_gate_the_geometry_target(self):
        with (
            patch.object(build, "verify_controls"),
            patch.object(build, "inspect_object", return_value=[]),
            patch.object(filters, "compare"),
            patch.object(subprocess, "run") as run,
            redirect_stdout(io.StringIO()) as output,
        ):
            for hashes in (
                ("wrong", build.EXPORT_INVENTORY),
                (build.EXPORT_CONTROL, "wrong"),
            ):
                with (
                    patch.object(build, "digests", return_value=hashes),
                    self.assertRaisesRegex(ValueError, "unreviewed export"),
                ):
                    build.main()
        self.assertNotIn("geometry", str(run.call_args_list))
        self.assertNotIn("Proposed", output.getvalue())

    def test_geometry_uses_the_guarded_entry_points_and_measured_export_delta(self):
        with (
            patch.object(build, "verify_export") as verify,
            patch.object(subprocess, "run") as run,
            patch.object(build, "inspect_object", return_value=[]) as inspect,
            patch.object(geometry, "compare") as compare,
            patch.object(
                build,
                "digests",
                return_value=(build.GEOMETRY_CONTROL, build.GEOMETRY_INVENTORY),
            ),
            redirect_stdout(io.StringIO()) as output,
        ):
            compare.side_effect = ValueError("changed geometry")
            with self.assertRaisesRegex(ValueError, "changed geometry"):
                build.verify_geometry()
            self.assertNotIn("Proposed", output.getvalue())
            compare.side_effect = None
            build.verify_geometry()
        self.assertEqual(verify.call_count, 2)
        run.assert_called_with(
            ["cmake", "--build", "build", "-j1", "--target", "geometry"], check=True
        )
        inspect.assert_called_with(
            build.GEOMETRY, build.GUARDED_ENTRIES, build.GUARDED_CALLS
        )
        compare.assert_called_with(build.EXPORT, build.GEOMETRY)
        self.assertIn(build.GEOMETRY_CONTROL + "  geometry.o", output.getvalue())
        self.assertNotIn("Proposed", output.getvalue())

    def test_either_changed_geometry_hash_blocks_the_extrusion_build(self):
        with (
            patch.object(build, "verify_export"),
            patch.object(build, "inspect_object", return_value=[]),
            patch.object(geometry, "compare"),
            patch.object(subprocess, "run") as run,
            redirect_stdout(io.StringIO()) as output,
        ):
            for hashes in (
                ("wrong", build.GEOMETRY_INVENTORY),
                (build.GEOMETRY_CONTROL, "wrong"),
            ):
                with (
                    patch.object(build, "digests", return_value=hashes),
                    self.assertRaisesRegex(ValueError, "unreviewed geometry"),
                ):
                    build.main()
        self.assertNotIn("measure.py", str(run.call_args_list))
        self.assertNotIn("Proposed", output.getvalue())

    def test_failed_handoff_stops_before_extrusion_inspection_or_report(self):
        with (
            patch.object(build, "verify_geometry"),
            patch.object(build, "checkpoint"),
            patch.object(
                subprocess,
                "run",
                side_effect=subprocess.CalledProcessError(1, "verify"),
            ) as run,
            patch.object(build, "inspect_object") as inspect,
            patch.object(build.measure, "report") as report,
            self.assertRaises(subprocess.CalledProcessError),
        ):
            build.main()
        run.assert_called_once_with(
            [sys.executable, "-B", build.ROOT / "measure.py"], check=True
        )
        inspect.assert_not_called()
        report.assert_not_called()

    def test_raw_measurement_requires_a_successful_extrusion_check(self):
        with (
            patch.object(build, "verify_geometry") as verify,
            patch.object(subprocess, "run") as run,
            patch.object(build, "inspect_object", return_value=[]) as inspect,
            patch.object(extrusion, "compare") as compare,
            patch.object(
                build,
                "digests",
                return_value=(build.EXTRUSION_CONTROL, build.EXTRUSION_INVENTORY),
            ),
            patch.object(build, "checkpoint", side_effect=[10, 20, 35, 36]),
            patch.object(build.measure, "report") as measure,
            redirect_stdout(io.StringIO()) as output,
        ):
            compare.side_effect = ValueError("changed extrusion")
            with self.assertRaisesRegex(ValueError, "changed extrusion"):
                build.main()
            measure.assert_not_called()
            self.assertNotIn("Proposed", output.getvalue())
            compare.side_effect = None
            build.main()
        self.assertEqual(verify.call_count, 2)
        run.assert_called_with(
            [sys.executable, "-B", build.ROOT / "measure.py"], check=True
        )
        inspect.assert_called_with(
            build.EXTRUSION, build.GUARDED_ENTRIES, build.GUARDED_CALLS
        )
        compare.assert_called_with(build.GEOMETRY, build.EXTRUSION)
        measure.assert_called_once_with()
        self.assertIn("including inspection: 15.0s", output.getvalue())
        self.assertIn(build.EXTRUSION_CONTROL + "  extrusion.o", output.getvalue())

    def test_both_extrusion_hashes_gate_raw_measurement(self):
        with (
            patch.object(build, "verify_geometry"),
            patch.object(build, "inspect_object", return_value=[]),
            patch.object(extrusion, "compare"),
            patch.object(subprocess, "run"),
            patch.object(build.measure, "report") as measure,
            redirect_stdout(io.StringIO()),
        ):
            for changed in (
                ("wrong", build.EXTRUSION_INVENTORY),
                (build.EXTRUSION_CONTROL, "wrong"),
            ):
                with (
                    patch.object(build, "digests", return_value=changed),
                    self.assertRaisesRegex(ValueError, "unreviewed extrusion"),
                ):
                    build.main()
            measure.assert_not_called()

    def test_resource_checkpoints_distinguish_elapsed_peak_and_current_usage(self):
        with (
            patch.object(build.time, "monotonic", return_value=16.2),
            patch.object(
                Path, "read_text", side_effect=["1048576\n", FileNotFoundError()]
            ),
            patch.object(build.shutil, "disk_usage") as disk,
            patch.object(build.os, "times") as times,
            redirect_stdout(io.StringIO()) as output,
        ):
            times.return_value.user = times.return_value.system = 1
            times.return_value.children_user = times.return_value.children_system = 2
            disk.return_value.used = 123
            self.assertAlmostEqual(build.checkpoint("stage", 10), 6.2)
            build.checkpoint("no cgroup metric", 10)
        self.assertIn(
            "6.2s elapsed, cgroup memory.peak=1048576, tmpfs used=123 bytes",
            output.getvalue(),
        )
        self.assertIn("memory.peak=unavailable", output.getvalue())
        self.assertIn("CPU=6.00s", output.getvalue())


class ExtrusionLink(unittest.TestCase):
    def test_virtual_only_references_are_not_counted_as_direct_calls(self):
        entries = {("reverse", "T"), ("split", "T")}
        refs = {
            ("R_AARCH64_CALL26", "split"): 2,
            ("R_AARCH64_ABS64", "reverse"): 1,
            ("R_AARCH64_CALL26", "other"): 7,
        }
        self.assertEqual(
            extrusion.text_references(entries, refs),
            {("split", "R_AARCH64_CALL26:2"), ("reverse", "R_AARCH64_ABS64:1")},
        )

    def test_exact_data_bindings_do_not_allow_arbitrary_weak_or_bss_entries(self):
        bindings = {"scale": "D", "id": "B", "vtable": "V"}
        control = dict.fromkeys(bindings, "U")
        self.assertEqual(
            abi.delta_with_bindings(control, bindings, bindings), (set(), set(), set())
        )
        for name, kind in bindings.items():
            for wrong in {"V", "W", "B", "T", "D", "U"} - {kind}:
                with self.subTest(name=name, kind=wrong), self.assertRaises(ValueError):
                    abi.delta_with_bindings(
                        control, {**bindings, name: wrong}, bindings
                    )
        with self.assertRaises(ValueError):
            abi.delta_with_bindings(
                {**control, "extra": "U"}, {**bindings, "extra": "V"}, bindings
            )

    def test_data_needs_both_got_halves_and_any_absolute_references(self):
        expected = {"scale": (2, 0, 0), "type": (1, 1, 2)}
        refs = {
            ("R_AARCH64_ADR_GOT_PAGE", "scale"): 2,
            ("R_AARCH64_LD64_GOT_LO12_NC", "scale"): 2,
            ("R_AARCH64_ADR_GOT_PAGE", "type"): 1,
            ("R_AARCH64_LD64_GOT_LO12_NC", "type"): 1,
            ("R_AARCH64_ABS64", "type"): 1,
            ("R_AARCH64_ADR_PREL_PG_HI21", "type"): 2,
            ("R_AARCH64_ADD_ABS_LO12_NC", "type"): 2,
        }
        extrusion.check_data(refs, expected, "control")
        for key, count in refs.items():
            with self.subTest(key=key), self.assertRaises(ValueError):
                extrusion.check_data({**refs, key: count - 1}, expected, "control")
        with self.assertRaises(ValueError):
            extrusion.check_data(
                {**refs, ("R_AARCH64_CALL26", "scale"): 1}, expected, "control"
            )

    def test_text_inventory_binds_each_call_and_absolute_target(self):
        text = {("one", "T"), ("two", "T")}
        old = {("R_AARCH64_CALL26", "one"): 2, ("R_AARCH64_ABS64", "two"): 1}
        new = {("R_AARCH64_CALL26", "one"): 3, ("R_AARCH64_ABS64", "two"): 2}
        with patch.multiple(
            extrusion,
            TEXT=abi.digest(text),
            OLD_REFS=abi.digest(extrusion.text_references(text, old)),
            NEW_REFS=abi.digest(extrusion.text_references(text, new)),
        ):
            extrusion.check_text(text, old, new)
            with self.assertRaisesRegex(ValueError, "definitions"):
                extrusion.check_text({("one", "T"), ("two", "W")}, old, new)
            with self.assertRaisesRegex(ValueError, "geometry references"):
                extrusion.check_text(text, new, new)
            moved = {("R_AARCH64_CALL26", "two"): 3, ("R_AARCH64_ABS64", "one"): 2}
            with self.assertRaisesRegex(ValueError, "function references"):
                extrusion.check_text(text, old, moved)

    def test_dropped_and_new_entries_must_both_be_unreferenced(self):
        dropped = {
            ("_ZN6Slic3r19ObjectWithTimestamp16s_last_timestampE", "U"),
            (next(name for name in geometry.ADDED if "chain_clipper" in name), "U"),
        }
        added = {(name, "U") for name in extrusion.INTRODUCED}
        extrusion.check_other(dropped, added, {}, {})
        with self.assertRaisesRegex(ValueError, "discards"):
            extrusion.check_other(set(), added, {}, {})
        with self.assertRaisesRegex(ValueError, "imports"):
            extrusion.check_other(dropped, added | {("extra", "w")}, {}, {})
        with self.assertRaisesRegex(ValueError, "discarded"):
            extrusion.check_other(
                dropped, added, {("R_AARCH64_ABS64", next(iter(dropped))[0]): 1}, {}
            )
        for name in extrusion.INTRODUCED:
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "SVG"):
                extrusion.check_other(
                    dropped, added, {}, {("R_AARCH64_CALL26", name): 1}
                )


class GeometryLink(unittest.TestCase):
    def test_only_the_named_weak_definitions_can_replace_undefined_symbols(self):
        original = dict.fromkeys(geometry.WEAK, "U")
        candidate = {name: kind for name, (kind, _, _) in geometry.WEAK.items()}
        self.assertEqual(Counter(candidate.values()), {"W": 12, "V": 3})
        self.assertEqual(
            geometry.check_bindings(original, candidate), (set(), set(), set())
        )
        for name, kind in candidate.items():
            for wrong in {"T", "W", "V", "U", "w"} - {kind}:
                with (
                    self.subTest(name=name, wrong=wrong),
                    self.assertRaises(ValueError),
                ):
                    geometry.check_bindings(original, {**candidate, name: wrong})
        with self.assertRaises(ValueError):
            geometry.check_bindings(
                {**original, "extra": "U"}, {**candidate, "extra": "W"}
            )
        with self.assertRaises(ValueError):
            geometry.check_bindings({}, candidate)

    def test_each_weak_function_call_and_both_vtable_relocations_are_required(self):
        for stage, slot in (("export", 1), ("geometry", 2)):
            refs = Counter()
            for name, record in geometry.WEAK.items():
                if record[0] == "W":
                    refs["R_AARCH64_CALL26", name] = record[slot]
                else:
                    refs["R_AARCH64_ADR_GOT_PAGE", name] = record[slot]
                    refs["R_AARCH64_LD64_GOT_LO12_NC", name] = record[slot]
            geometry.check_weak_relocations(refs, stage)
            for key in refs:
                wrong = refs.copy()
                wrong[key] -= 1
                with self.subTest(stage=stage, key=key), self.assertRaises(ValueError):
                    geometry.check_weak_relocations(wrong, stage)
            with self.assertRaises(ValueError):
                geometry.check_weak_relocations(
                    refs, "geometry" if slot == 1 else "export"
                )

    def test_exact_seven_imports_but_only_nextafter_has_a_relocation(self):
        imports = {(name, "U") for name in geometry.ADDED}
        self.assertEqual(len(imports), 7)
        refs = Counter({("R_AARCH64_CALL26", "nextafter"): 1})
        geometry.check_imports(imports, refs)
        for wrong in (
            imports ^ {("nearbyint", "U"), ("nearbyint", "w")},
            imports ^ {("atof", "U"), ("nearbyint", "U")},
        ):
            with self.assertRaisesRegex(ValueError, "imports"):
                geometry.check_imports(wrong, refs)
        for wrong in (
            Counter(),
            refs + refs,
            refs + Counter({("R_AARCH64_ABS64", "nearbyint"): 1}),
        ):
            with self.assertRaisesRegex(ValueError, "relocations"):
                geometry.check_imports(imports, wrong)

    def test_vendor_arc_overload_and_call_must_survive(self):
        required = {(filters.ARC_LENGTH, "T")}
        calls = Counter({("R_AARCH64_CALL26", filters.ARC_LENGTH): 1})
        geometry.check_arc(required, calls, calls)
        for wrong in (
            {(filters.ARC_LENGTH, "W")},
            {(filters.ARC_LENGTH + "_overload", "T")},
        ):
            with self.assertRaisesRegex(ValueError, "not resolved"):
                geometry.check_arc(wrong, calls, calls)
        for before, after in (
            (Counter(), calls),
            (calls, calls + calls),
            (calls, Counter({("R_AARCH64_ABS64", filters.ARC_LENGTH): 1})),
        ):
            with self.assertRaisesRegex(ValueError, "changed cooling"):
                geometry.check_arc(required, before, after)

    def test_abi_digest_preserves_type_and_raw_name(self):
        expected = fixtures.digest(b"T C1\nT C2\nU other\n")
        entries = [("other", "U"), ("C2", "T"), ("C1", "T")]
        self.assertEqual(abi.digest(entries), expected)
        for change in (("other", "w"), ("other2", "U")):
            self.assertNotEqual(abi.digest([change, *entries[1:]]), expected)

    def test_new_references_report_actual_relocations_not_just_net_change(self):
        added = {("C1", "U"), ("C2", "U"), ("other", "w")}
        refs = Counter(
            {
                ("R_AARCH64_CALL26", "C1"): 2,
                ("R_AARCH64_ABS64", "C1"): 1,
                ("R_AARCH64_CALL26", "C2"): 1,
                ("R_AARCH64_CALL26", "C11"): 4,
            }
        )
        with (
            patch.object(
                subprocess, "check_output", return_value="same()\nsame()\nother\n"
            ) as demangle,
            redirect_stdout(io.StringIO()) as output,
        ):
            abi.report_new("Geometry", added, refs)
        demangle.assert_called_once_with(
            ["c++filt"], input="C1\nC2\nother\n", text=True
        )
        self.assertEqual(
            output.getvalue().splitlines(),
            [
                "Geometry new: same(), 3 retained relocations",
                "Geometry new: same(), 1 retained relocations",
                "Geometry new: other, 0 retained relocations",
            ],
        )


class ExportFilters(unittest.TestCase):
    def test_only_the_measured_filter_delta_can_be_reported(self):
        data = {(filters.COMMENT_FLAG, "D")}
        functions = {(f"f{i}", "T") for i in range(70)}
        dropped = {(name, "U") for name in filters.DROPPED}
        introduced = {(name, "U") for name in filters.ADDED}
        filters.check_delta(functions | data, dropped, introduced)
        for changes in (
            (functions, dropped, introduced),
            (functions | {("other", "D")}, dropped, introduced),
            (functions | data, dropped | {("other", "U")}, introduced),
            (functions | data, dropped, introduced | {("extra", "w")}),
            (functions | data, dropped, introduced ^ {("atan", "U"), ("atan2", "U")}),
        ):
            with self.assertRaises(ValueError):
                filters.check_delta(*changes)

    def test_new_dependencies_need_calls_and_discarded_names_must_be_unused(self):
        text = "".join(f"0010 R_AARCH64_CALL26 {name}\n" for name in filters.ADDED)
        self.enterContext(redirect_stdout(io.StringIO()))
        with patch.object(subprocess, "check_output") as objdump:
            objdump.return_value = text
            after = abi.references(build.EXPORT)
            filters.check_references(Counter(), after)
            for replacement in ("atan2", "atan.stub"):
                objdump.return_value = text.replace(" atan\n", f" {replacement}\n")
                with self.assertRaisesRegex(ValueError, "no retained call"):
                    filters.check_references(Counter(), abi.references(build.EXPORT))
        reader = next(iter(filters.DROPPED))
        with self.assertRaisesRegex(ValueError, "referenced symbol"):
            filters.check_references(Counter({("R_AARCH64_ABS64", reader): 1}), after)

    def test_filters_must_be_retained_as_strong_text_including_abi_tagged_methods(self):
        text = "\n".join(f"0 T {name}()" for name in filters.ENTRIES)
        text = text.replace("process_layer(", "process_layer[abi:cxx11](")
        filters.require_filters(text)
        for name in (
            "Slic3r::CoolingBuffer::process_layer",
            "PchipInterpolatorHelper::interpolate",
        ):
            with (
                self.subTest(name=name),
                self.assertRaisesRegex(ValueError, "missing export"),
            ):
                filters.require_filters(text.replace(" T " + name, " W " + name))

    def test_measure_both_sides_even_if_the_net_change_is_zero(self):
        before = abi.parse("C1 U\nC2 U\nother U\noptional w\n")
        after = abi.parse(
            "C1 T 0 18\nC2 T 0 18\nother U\noptional w\nadded U\nextra v\n"
        )
        self.assertEqual(
            abi.delta(before, after),
            ({("C1", "T"), ("C2", "T")}, set(), {("added", "U"), ("extra", "v")}),
        )

    def test_dropped_or_weakened_references_are_not_resolutions(self):
        self.assertEqual(
            abi.delta({"writer": "U", "flag": "U"}, {"flag": "D"}),
            ({("flag", "D")}, {("writer", "U")}, set()),
        )
        for changed in ({"writer": "W"}, {"writer": "w"}, {"writer": "B"}):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                abi.delta({"writer": "U"}, changed)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            abi.parse("writer T 0 4\nwriter U\n")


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
