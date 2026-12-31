import os
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
PRUSA = ROOT / "engines/prusaslicer"


def pins(*files):
    return "".join((PRUSA / file).read_text() for file in files)


ARM = pins("candidate.sha256", "config/config-reference.sha256", "stock/stock-reference.sha256")
AMD = pins("stock/amd64/candidate.sha256", "stock/amd64/config-reference.sha256",
           "stock/amd64/stock-reference.sha256")
WASM = pins("wasm/plan-compiler.sha256", "config/config.sha256", "wasm/plan-singleton.sha256",
            "stock/plan-stock.sha256")


class StockBuild(unittest.TestCase):
    def setUp(self):
        self.temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.calls = self.temp / "calls"
        self.stub("uname", 'test "$*" = -sm\necho "$HOST_OS_CPU"')
        self.stub("curl", 'echo fetch >> "$TMPDIR/calls"')
        self.stub("python3", 'test "$2" = engines/prusaslicer/profiles.py\necho audit')
        self.stub("docker", """
if [ "$1" = info ]; then
    test "$2" = --format
    test "$3" = '{{.OSType}}/{{.Architecture}}'
    echo "$DAEMON"
    exit 0
fi
echo "$1 $6" >> "$TMPDIR/calls"
test "$1 $2 $3 $4 $5" = "build --no-cache --platform linux/$CPU --target"
case "$6" in
    stock-native-identities) dir=native; report=native.sha256 ;;
    stock-wasm-identities)
        test "$7 $8" = "--build-arg PLANNER_CXX_OPT=-O2"
        shift 2
        dir=modules; report=wasm.sha256 ;;
    *) exit 2 ;;
esac
test "$7 $8" = "--output type=local,dest=$9/$dir"
for file in build-reference.sh stock/reference.cpp stock/wasm.hpp config/observer.cpp \
    config/module.cpp config/config.sha256 wasm/plan-compiler.sha256 wasm/plan-singleton.sha256; do
    test -s "$9/$file"
done
for file in node_modules stock/run.sh run.sh wasm/export_link.py; do test ! -e "$9/$file"; done
mkdir "$9/$dir"
cp "$TMPDIR/$report" "$9/$dir/"
echo building
if [ "$dir" = "$FAIL" ]; then exit 17; fi
""")

    def stub(self, name, body):
        command = self.temp / name
        command.write_text("#!/bin/sh\nset -eu\n" + body)
        command.chmod(0o700)

    def build(self, cpu, *extra, host=None, daemon=None, native=None, wasm=WASM, fail=""):
        machine = {"amd64": "x86_64", "arm64": "aarch64"}[cpu]
        self.calls.write_text("")
        if native is None:
            native = AMD if cpu == "amd64" else ARM
        (self.temp / "native.sha256").write_text(native)
        (self.temp / "wasm.sha256").write_text(wasm)
        env = dict(os.environ, TMPDIR=str(self.temp), PATH=f"{self.temp}:{os.environ['PATH']}",
                   CPU=cpu, HOST_OS_CPU=host or f"Linux {machine}", DAEMON=daemon or f"linux/{machine}", FAIL=fail)
        result = subprocess.run(
            ["sh", PRUSA / "verify.sh", f"--{cpu}-stock-build", *extra],
            cwd=ROOT, env=env, capture_output=True, text=True, timeout=10,
        )
        if result.returncode:
            self.assertEqual(result.stdout, "")
        return result

    def test_only_complete_pairs_in_order(self):
        self.assertEqual([line[64:] for line in AMD.splitlines()], [line[64:] for line in ARM.splitlines()])
        self.assertTrue(all(a != b for a, b in zip(AMD.splitlines(), ARM.splitlines(), strict=True)))
        for cpu, native in (("amd64", AMD), ("arm64", ARM)):
            result = self.build(cpu)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, native + WASM)
            self.assertEqual(self.calls.read_text().splitlines(),
                             ["fetch"] * 7 + ["build stock-native-identities", "build stock-wasm-identities"])

    def test_refuse_mixed_modes_or_foreign_platform_before_fetch(self):
        self.assertEqual(self.build("amd64", "--stock-plan").returncode, 2)
        self.assertEqual(self.calls.read_text(), "")
        for cpu, mismatch in (("amd64", {"host": "Linux aarch64"}), ("arm64", {"host": "Linux x86_64"}),
                              ("amd64", {"host": "Darwin x86_64"}), ("amd64", {"daemon": "linux/aarch64"}),
                              ("arm64", {"daemon": "linux/amd64"}), ("amd64", {"daemon": "windows/amd64"})):
            self.assertNotEqual(self.build(cpu, **mismatch).returncode, 0)
            self.assertEqual(self.calls.read_text(), "")

    def test_stock_replay_cannot_fall_back_to_foreign_docker(self):
        for machine, daemon in (("aarch64", "linux/amd64"), ("x86_64", "linux/arm64")):
            with self.subTest(machine=machine):
                env = dict(os.environ, TMPDIR=str(self.temp), PATH=f"{self.temp}:{os.environ['PATH']}",
                           HOST_OS_CPU=f"Linux {machine}", DAEMON=daemon)
                run = subprocess.run(
                    ["sh", PRUSA / "verify.sh", "--stock-plan"], cwd=ROOT, env=env,
                    capture_output=True, text=True, timeout=10,
                )
                self.assertNotEqual(run.returncode, 0)
                self.assertIn("matching native Linux", run.stderr)
                self.assertFalse(self.calls.exists())

    def test_no_partial_report_on_failure_or_invalid_native_records(self):
        for step in ("native", "modules"):
            self.assertEqual(self.build("amd64", fail=step).returncode, 17)
        for cpu, invalid in (("arm64", AMD), ("amd64", ARM), ("amd64", ""), ("amd64", AMD[66:]), ("amd64", AMD + AMD)):
            self.assertNotEqual(self.build(cpu, native=invalid).returncode, 0)
            self.assertNotIn("stock-wasm-identities", self.calls.read_text())

    def test_report_drift_but_never_accept_new_wasm(self):
        for line in WASM.splitlines():
            measured = "f" * 64 + line[64:]
            result = self.build("amd64", wasm=WASM.replace(line, measured))
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(measured, result.stderr)
