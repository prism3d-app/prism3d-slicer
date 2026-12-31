"""Check the raw handoff with synthetic inputs, without Ninja or vendor sources."""

import hashlib
import io
import json
import unittest
from contextlib import redirect_stdout
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import call, patch

measure = import_module("engines.elegoo-slicer.print.measure")


def link(target, names):
    inputs = " ".join(f"{measure.BUILD}/./{name}" for name in names)
    return {
        "output": f"CMakeFiles/{target}",
        "command": f"cd {measure.BUILD} && /usr/bin/ld -r --gc-sections -u main -o {target}.o {inputs}",
    }


class RawInputs(unittest.TestCase):
    def setUp(self):
        self.names = [f"CMakeFiles/group.dir/{n}.cpp.o" for n in range(56)]
        self.objects = [{"output": name} for name in reversed(self.names)]

    def test_measure_the_configured_header_not_the_vendor_template(self):
        with (
            patch.object(
                measure.subprocess, "check_output", return_value="/gcc/cc1plus\n"
            ),
            patch.object(Path, "read_text", return_value="archive-hash  /src.tgz\n"),
            patch.object(measure, "sha256", return_value="file-hash"),
        ):
            inputs = dict(measure.build_inputs())
        self.assertEqual(inputs["source.tar.gz"], "archive-hash")
        self.assertIn("/tmp/build/libslic3r_version.h", inputs)
        self.assertIn("/tmp/build/libslic3r/Model.hpp", inputs)
        self.assertIn("/tmp/build/backup.inc", inputs)
        self.assertIn("/gcc/cc1plus", inputs)

    def test_link_order_not_directory_database_or_alphabetical_order(self):
        entries = [
            link("geometry", self.names[:48]),
            link("extrusion", self.names),
            *self.objects,
        ]
        self.assertEqual(measure.ordered_compiles(entries), self.objects[::-1])
        entries[1] = link("extrusion", self.names[:48] + self.names[48:][::-1])
        changed = measure.ordered_compiles(entries)
        self.assertNotEqual(measure.digest(changed), measure.digest(self.objects[::-1]))

    def test_no_partial_inventory_or_substituted_link(self):
        prefix = self.names[:48]
        geometry = link("geometry", prefix)
        extrusion = link("extrusion", self.names)
        for links in (
            [link("geometry", prefix[::-1]), extrusion],
            [geometry, link("extrusion", self.names[:-1])],
            [geometry, link("extrusion", self.names[:-1] + self.names[:1])],
            [geometry, link("extrusion", self.names[:-1] + ["geometry.o"])],
            [geometry, extrusion, self.objects[0]],
            [
                geometry,
                {**extrusion, "command": extrusion["command"].replace("-r ", "")},
            ],
        ):
            with self.assertRaises(ValueError):
                measure.ordered_compiles([*self.objects, *links])

    def test_ordered_rows_bind_bytes_source_and_compile_options(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(measure, "BUILD", root))
        obj = root / "file.cpp.o"
        source = root / "file.cpp"
        obj.write_bytes(b"abc")
        source.write_bytes(b"def")
        entry = {"output": obj.name, "file": str(source), "command": "c++ -c file.cpp"}
        row = measure.object_row(entry)
        expected = hashlib.sha256(b"abc").hexdigest()
        self.assertEqual(row[:3], [obj.name, 3, expected])
        self.assertEqual(row[3:5], [str(source), hashlib.sha256(b"def").hexdigest()])
        self.assertNotEqual(
            row, measure.object_row({**entry, "command": "c++ -O2 -c file.cpp"})
        )
        source.write_bytes(b"fed")
        self.assertNotEqual(row, measure.object_row(entry))
        source.write_bytes(b"def")
        obj.write_bytes(b"cba")
        self.assertNotEqual(row, measure.object_row(entry))
        self.assertEqual(obj.read_bytes(), b"cba")

    def test_printed_rows_reproduce_all_three_group_digests(self):
        rows = [[name, 3] for name in self.names]
        with (
            patch.object(
                measure, "verified_inputs", return_value=([["input", "sha"]], rows)
            ),
            redirect_stdout(io.StringIO()) as output,
        ):
            measure.report()
        lines = output.getvalue().splitlines()
        rows = [
            line.split(": ", 1)[1]
            for line in lines
            if line.startswith("Raw ") and line[4].isdigit()
        ]
        self.assertEqual([json.loads(row)[0] for row in rows], self.names)
        for name, part in (
            ("geometry", rows[:48]),
            ("entities", rows[48:]),
            ("extrusion", rows),
        ):
            digest = hashlib.sha256(("\n".join(part) + "\n").encode()).hexdigest()
            self.assertIn(
                f"Raw {name}: {len(part)} objects, {3 * len(part)} bytes, SHA-256: {digest}",
                lines,
            )


class GeometryHandoff(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.enterContext(patch.object(measure, "BUILD", self.root))
        self.enterContext(redirect_stdout(io.StringIO()))
        self.names = [f"{n}.cpp.o" for n in range(56)]
        self.paths = [self.root / name for name in self.names]
        self.entries = []
        for path in self.paths:
            path.write_bytes(path.name.encode())
            source = path.with_suffix("")
            source.write_text("synthetic source")
            self.entries.append(
                {
                    "output": path.name,
                    "file": str(source),
                    "command": f"c++ -c {source}",
                }
            )
        rows = [measure.object_row(entry) for entry in self.entries]
        self.inputs = [["compiler", "synthetic digest"]]
        self.enterContext(
            patch.multiple(
                measure,
                INPUTS=measure.digest(self.inputs),
                GEOMETRY=measure.digest(rows[:48]),
                ENTITIES=measure.digest(rows[48:]),
                EXTRUSION=measure.digest(rows),
            )
        )
        self.enterContext(
            patch.object(measure, "build_inputs", return_value=self.inputs)
        )
        self.query = self.enterContext(patch.object(measure.subprocess, "check_output"))
        self.run = self.enterContext(patch.object(measure.subprocess, "run"))
        self.configure(self.names)

    def configure(self, names):
        self.query.return_value = json.dumps(
            [*self.entries, link("geometry", names[:48]), link("extrusion", names)]
        )

    def test_refuse_incomplete_or_changed_prefix_before_compilation_then_recover(self):
        obj = self.paths[0]
        original = obj.read_bytes()
        obj.unlink()
        with self.assertRaisesRegex(ValueError, "regular raw object"):
            measure.handoff()
        obj.symlink_to(self.paths[1])
        with self.assertRaisesRegex(ValueError, "regular raw object"):
            measure.handoff()
        obj.unlink()
        obj.write_bytes(original[::-1])
        with self.assertRaisesRegex(ValueError, "raw geometry"):
            measure.handoff()
        self.run.assert_not_called()
        obj.write_bytes(original)
        measure.handoff()
        self.assertEqual(self.run.call_count, 2)

    def test_require_reviewed_order_source_compile_command_and_tools(self):
        self.configure(self.names[:48][::-1] + self.names[48:])
        with self.assertRaisesRegex(ValueError, "raw geometry"):
            measure.handoff()
        self.configure(self.names)
        source = Path(self.entries[0]["file"])
        source.write_text("other source")
        with self.assertRaisesRegex(ValueError, "raw geometry"):
            measure.handoff()
        source.write_text("synthetic source")
        self.entries[0]["command"] += " -O2"
        self.configure(self.names)
        with self.assertRaisesRegex(ValueError, "raw geometry"):
            measure.handoff()
        self.inputs[0][1] = "different tool"
        with self.assertRaisesRegex(ValueError, "build inputs"):
            measure.handoff()
        self.run.assert_not_called()

    def test_recheck_prefix_after_entity_build_and_reject_bad_tail_or_total(self):
        obj = self.paths[1]
        original = obj.read_bytes()
        self.run.side_effect = lambda *args, **kwargs: obj.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "raw geometry"):
            measure.handoff()
        obj.write_bytes(original)
        self.run.side_effect = None
        self.configure(self.names[:48] + self.names[48:][::-1])
        with self.assertRaisesRegex(ValueError, "raw entity"):
            measure.handoff()
        self.configure(self.names)
        with (
            patch.object(measure, "EXTRUSION", "wrong"),
            self.assertRaisesRegex(ValueError, "raw extrusion"),
        ):
            measure.handoff()
        self.assertEqual(
            [c.args[0][-1] for c in self.run.call_args_list], ["entities"] * 3
        )

    def test_only_build_entities_then_link_checked_raw_paths_in_order(self):
        for path in self.paths[48:]:
            path.unlink()

        def compile_entities(command, **kwargs):
            if command[0] == "cmake":
                for path in self.paths[48:]:
                    path.write_bytes(path.name.encode())

        self.run.side_effect = compile_entities
        measure.handoff()
        query = call(["ninja", "-C", self.root, "-t", "compdb"])
        self.assertEqual(self.query.call_args_list, [query, query])
        link_args = [
            "/usr/bin/ld",
            "-r",
            "--gc-sections",
            "-u",
            "main",
            "-o",
            "extrusion.o",
        ]
        self.assertEqual(
            self.run.call_args_list,
            [
                call(
                    ["cmake", "--build", self.root, "-j1", "--target", "entities"],
                    check=True,
                ),
                call([*link_args, *map(str, self.paths)], cwd=self.root, check=True),
            ],
        )
