"""Measure synthetic link inputs, without Ninja, Docker or manufacturer sources."""

import hashlib
import io
import json
import unittest
from contextlib import redirect_stdout
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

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
        entries = [
            *self.objects,
            link("geometry", self.names[:48]),
            link("extrusion", self.names),
        ]
        with (
            patch.object(
                measure.subprocess, "check_output", return_value=json.dumps(entries)
            ) as query,
            patch.object(measure, "build_inputs", return_value=[["input", "sha"]]),
            patch.object(
                measure, "object_row", side_effect=lambda entry: [entry["output"], 3]
            ),
            redirect_stdout(io.StringIO()) as output,
        ):
            measure.report()
        query.assert_called_once_with(["ninja", "-C", measure.BUILD, "-t", "compdb"])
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
