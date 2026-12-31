import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engines.prusaslicer import profiles
from engines.prusaslicer.stock import build


ROOT = Path(__file__).resolve().parents[3]
PRUSA = ROOT / "engines/prusaslicer"
SOURCE = (PRUSA / "inputs.sha256").read_text().split()[0]
INPUTS = f"{SOURCE}  source.tgz\n{profiles.CATALOG}  resources/profiles/PrusaResearch.ini\n"
NATIVE = f"{'a' * 64}  toolchain.tsv\n{'b' * 64}  upstream-native.o\n"
WASM = f"{'c' * 64}  upstream-wasm.o\n"


class StockBuild(unittest.TestCase):
    def setUp(self):
        self.temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.calls = self.temp / "calls"
        self.stub("uname", 'test "$*" = -sm\necho "$HOST_OS_CPU"')
        self.stub("curl", 'echo fetch >> "$TMPDIR/calls"\nexit 17')
        self.stub("docker", """
test "$1 $2" = "info --format"
test "$3" = '{{.OSType}}/{{.Architecture}}'
echo "$DAEMON"
""")

    def stub(self, name, body):
        command = self.temp / name
        command.write_text("#!/bin/sh\nset -eu\n" + body)
        command.chmod(0o700)

    def launch(self, *args, host="Linux x86_64", daemon="linux/amd64"):
        env = dict(os.environ, TMPDIR=str(self.temp), PATH=f"{self.temp}:{os.environ['PATH']}",
                   HOST_OS_CPU=host, DAEMON=daemon)
        result = subprocess.run(["sh", PRUSA / "verify.sh", *args], env=env, cwd=ROOT,
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.stdout, "")
        return result

    def test_refuse_foreign_or_mixed_and_retired_modes_before_fetch(self):
        for args in ((), ("--stock-plan",), ("--stock-plan-build",), ("--wasm",), ("--export-link",),
                     ("--singleton",), ("--amd64-stock-build", "--stock-plan")):
            self.assertEqual(self.launch(*args).returncode, 2)
        for cpu, mismatch in (("arm64", {}), ("amd64", {"host": "Darwin x86_64"}),
                              ("amd64", {"daemon": "linux/aarch64"}),
                              ("arm64", {"host": "Linux aarch64"}),
                              ("amd64", {"daemon": "windows/amd64"})):
            self.assertEqual(self.launch(f"--{cpu}-stock-build", **mismatch).returncode, 2)
        self.assertFalse(self.calls.exists())

    def test_native_selectors_propagate_fetch_failure(self):
        for cpu, host in (("arm64", "aarch64"), ("amd64", "x86_64")):
            result = self.launch(f"--{cpu}-stock-build", host=f"Linux {host}", daemon=f"linux/{cpu}")
            self.assertEqual(result.returncode, 17, result.stderr)
        self.assertEqual(self.calls.read_text().splitlines(), ["fetch", "fetch"])

    def test_build_failure_cannot_return_a_stale_or_partial_report(self):
        failure = subprocess.CalledProcessError(17, "docker")
        with patch.object(build, "prepare", return_value=SOURCE), \
                patch.object(subprocess, "run", side_effect=failure), \
                patch.object(build, "report") as report:
            with self.assertRaises(subprocess.CalledProcessError):
                build.build("amd64")
            report.assert_not_called()

    def test_both_targets_require_compilation_partial_link_and_defined_symbols(self):
        for command in ("g++", "em++", "ld", "wasm-ld", "nm", "emnm"):
            self.stub(command, """
echo "${0##*/} $*" >> "$TMPDIR/calls"
if [ "${0##*/}" = "$FAIL" ]; then exit 17; fi
""")
        for target, tools in (("native", ["g++", "ld", "nm"]), ("wasm", ["em++", "wasm-ld", "emnm"])):
            for fail in [*tools, "missing-symbols"]:
                self.calls.write_text("")
                env = dict(os.environ, TMPDIR=str(self.temp),
                           PATH=f"{self.temp}:{os.environ['PATH']}", FAIL=fail)
                result = subprocess.run(["sh", PRUSA / "stock/compile.sh", target],
                                        env=env, cwd=self.temp, capture_output=True, timeout=10)
                self.assertEqual(result.returncode, 1 if fail == "missing-symbols" else 17)
                calls = self.calls.read_text().splitlines()
                if fail == "missing-symbols":
                    self.assertEqual([line.split()[0] for line in calls], [tools[0]] * 5 + tools[1:])
                    units = ("Print", "Fill/FillRectilinear", "Feature/FuzzySkin/FuzzySkin",
                             "GCode/GCodeProcessor", "PlaceholderParser")
                    for line, unit in zip(calls[:5], units, strict=True):
                        self.assertIn(f"/upstream/src/libslic3r/{unit}.cpp ", line)
                    self.assertIn(f"-o upstream-{target}.o", calls[-2])
                    self.assertIn(f"--defined-only upstream-{target}.o", calls[-1])

    def test_only_clean_sources_and_both_object_reports(self):
        rows = json.loads((PRUSA / "config/measurements.json").read_text())["rows"]
        self.enterContext(patch.object(profiles, "catalog"))
        audit = self.enterContext(patch.object(profiles, "audit"))
        audit.side_effect = lambda _, row: rows[row[0]]["chains"]
        fetched = []

        def run(args, *, check, stdout):
            self.assertTrue(check)
            if args[0] == "curl":
                self.assertIn("https://codeload.github.com/", args[-3])
                fetched.append(args[-1].name)
                args[-1].touch()
                return
            self.assertEqual(args[:-2], [
                "docker", "build", "--no-cache", "--progress=plain", "--platform", f"linux/{cpu}",
                "--target", "upstream-identities", "--output",
            ])
            context = args[-1]
            self.assertEqual(args[-2], f"type=local,dest={context}/checksums")
            archives = ["source.tgz", "heatshrink.zip", "bgcode.zip", "nanosvg.zip"]
            self.assertEqual(fetched, archives)
            self.assertEqual({path.name for path in context.iterdir()},
                             {*archives, "Dockerfile", "compile.sh", "archives.sha256"})
            pins = (PRUSA / "inputs.sha256").read_text().splitlines()
            self.assertEqual((context / "archives.sha256").read_text().splitlines(),
                             [pin for pin in pins if pin.split()[1] in archives])
            for name in ("Dockerfile", "compile.sh"):
                self.assertEqual((context / name).read_bytes(), (PRUSA / "stock" / name).read_bytes())
            out = context / "checksums"
            out.mkdir()
            self.write_reports(out)

        with patch.object(subprocess, "run", side_effect=run):
            for cpu in ("amd64", "arm64"):
                fetched.clear()
                self.assertEqual(build.build(cpu), INPUTS + NATIVE + WASM)
            self.assertEqual(audit.call_count, 6)
            audit.side_effect = None
            audit.return_value = {}
            with self.assertRaisesRegex(ValueError, "inheritance drift"):
                build.build("amd64")

    def write_reports(self, directory, inputs=INPUTS, native=NATIVE, wasm=WASM):
        for name, body in (("inputs", inputs), ("native", native), ("wasm", wasm)):
            (directory / f"{name}.sha256").write_text(body)

    def test_never_accept_missing_drifted_malformed_or_legacy_records(self):
        for invalid in ({"inputs": INPUTS.replace(SOURCE, "f" * 64)},
                        {"inputs": INPUTS.replace(profiles.CATALOG, "f" * 64)},
                        {"native": ""}, {"native": NATIVE + NATIVE}, {"wasm": WASM[:-1]},
                        {"native": NATIVE.replace("upstream-native.o", "stock-reference")},
                        {"wasm": WASM.replace("upstream-wasm.o", "plan-stock.wasm")},
                        {"wasm": WASM.replace("c", "z")}, {"wasm": WASM + "log\n"}):
            self.write_reports(self.temp, **invalid)
            with self.assertRaises(ValueError):
                build.report(self.temp, SOURCE)
