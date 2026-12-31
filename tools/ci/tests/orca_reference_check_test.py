"""No engine, Docker daemon, native code or caller-supplied data needed."""

import io
import json
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

check = import_module("engines.orca-adapter.reference_check")
portable = import_module("engines.orca-adapter.portable_replay")
DRIVER = "298bfe8c84ec121005184fdda75700a1e8f622243991ef98e316592de427f36c"
COMMAND = ["sh", check.build.HERE / "verify-reference.sh"]
PORTABLE = ["sh", check.build.HERE / "portable-replay.sh"]


class NativeReplay(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_only_native_architectures_with_no_arguments_or_other_modes(self):
        for args in ([], ["--other"], ["--arm64", "--amd64"], ["--amd64", "APP"], ["--amd64", "--capacity"]):
            run = subprocess.run([*COMMAND, *args], capture_output=True)
            self.assertEqual(run.returncode, 2)
            self.assertIn(b"Usage:", run.stderr)
        env = {**os.environ, "RUNNER_OS": "Linux", "RUNNER_ARCH": "ARM64"}
        run = subprocess.run([*COMMAND, "--amd64"], env=env, capture_output=True)
        self.assertEqual(run.returncode, 2)
        self.assertIn(b"Linux/X64", run.stderr)
        env["RUNNER_ARCH"] = "X64"
        run = subprocess.run([*COMMAND, "--arm64"], env=env, capture_output=True)
        self.assertEqual(run.returncode, 2)
        self.assertIn(b"Linux/ARM64", run.stderr)

    def test_missing_partial_arm_or_stale_inputs_cannot_stage_a_launch(self):
        lock = self.root / "lock"
        reviewed = check.LOCKS["amd64"].read_text()
        with patch.dict(check.LOCKS, amd64=lock):
            for bad in ("", reviewed.replace(DRIVER, check.capacity.NATIVE), reviewed + reviewed):
                lock.write_text(bad)
                with self.assertRaises(ValueError):
                    check.stage(self.root, "amd64")
        with patch.dict(check.LOCKS, arm64=check.LOCKS["amd64"]):
            with self.assertRaisesRegex(ValueError, "architecture"):
                check.stage(self.root, "arm64")
        (self.root / "nine.stl").write_bytes(b"changed")
        with redirect_stderr(io.StringIO()), self.assertRaisesRegex(ValueError, "nine.stl"):
            check.stage(self.root, "amd64")
        self.assertNotIn("plate-check", (self.root / "Dockerfile").read_text())

    def test_actual_replay_shell_checks_pins_before_both_bounded_launches(self):
        # Use the real fixture generator; Docker records the staged file and
        # refuses the build. No fallback or evidence from a previous run.
        for name, body in (
            ("uname", 'echo Linux "$MACHINE"'),
            ("docker", """
if [ "$1" = info ]; then echo linux/"$CPU"; exit; fi
test "$1" = buildx
echo "$*" > "$LOG/args"
for arg in "$@"; do
    case "$arg" in recipe=*) cp "${arg#recipe=}/Dockerfile" "$LOG/staged" ;; esac
done
exit 17
"""),
        ):
            path = self.root / name
            path.write_text("#!/bin/sh\nset -eu\n" + body)
            path.chmod(0o755)
        env = {
            **os.environ, "PATH": f"{self.root}:{os.environ['PATH']}", "LOG": str(self.root),
            "RUNNER_OS": "Linux",
        }
        for cpu, machine, runner in (("amd64", "x86_64", "X64"), ("arm64", "aarch64", "ARM64")):
            with self.subTest(cpu=cpu):
                env.update(CPU=cpu, MACHINE=machine, RUNNER_ARCH=runner)
                self.check_recipe(cpu, env, [*COMMAND, f"--{cpu}"], "plate-native", "reference")
                self.check_recipe(cpu, env, PORTABLE, "portable-build", "portable")

    def check_recipe(self, cpu, env, command, source, lock):
        run = subprocess.run(command, env=env, capture_output=True)
        self.assertEqual(run.returncode, 17, run.stderr)
        self.assertEqual(run.stdout, b"")
        self.assertIn(f"--platform linux/{cpu}", (self.root / "args").read_text())
        self.assertIn("--target plate-results --no-cache-filter plate-check", (self.root / "args").read_text())
        recipe = (self.root / "staged").read_text()
        self.assertEqual(recipe.count("timeout "), 2)
        self.assertEqual(check.reviewed(cpu), DRIVER if cpu == "amd64" else check.capacity.NATIVE)
        build, launch = recipe.split(f"FROM {source} AS plate-check")
        if source == "portable-build":
            self.assertLess(build.index("sha256sum -c /reviewed.sha256"), build.index("python3 -B portable_build.py"))
            self.assertIn("cp /work/portable.sha256 /identity.sha256", launch)
            self.assertNotIn("fma_cpu", recipe)
        guards, commands = launch.split("timeout -k 5 60 native-build/reference pair")
        for expected in (
            "USER 10001", "RUN --network=none --mount=type=tmpfs,target=/tmp,size=268435456",
            f"COPY --from=adapter {lock}-${{TARGETARCH}}.sha256 /reviewed.sha256",
            "cmp /reviewed.sha256 /identity.sha256", "sha256sum -c /reviewed.sha256",
            check.capacity.NINE, "ulimit -f 163840",
        ):
            self.assertIn(expected, guards)
        self.assertIn("timeout -k 5 480 native-build/reference nine", commands)
        self.assertTrue(commands.startswith(" >/dev/null 2>/evidence/pair.trace;"))
        self.assertIn("native-build/reference nine >/dev/null 2>&1", commands)
        self.assertIn("/evidence/pair.*", launch)

    def test_portable_replay_refuses_arguments_and_wrong_or_incomplete_builds(self):
        run = subprocess.run([*PORTABLE, "--amd64"], capture_output=True)
        self.assertEqual(run.returncode, 2)
        self.enterContext(redirect_stderr(io.StringIO()))
        lock = self.root / "portable.sha256"
        amd = portable.LOCKS["amd64"].read_bytes()
        for bad in (check.LOCKS["amd64"].read_bytes(), portable.LOCKS["arm64"].read_bytes(),
                    amd[amd.index(b"\n") + 1:], amd + amd, amd.replace(b"Flow.cpp", b"Other.cpp")):
            lock.write_bytes(bad)
            with patch.dict(portable.LOCKS, amd64=lock), self.assertRaisesRegex(ValueError, "portable.sha256"):
                portable.stage(self.root, "amd64")
            self.assertNotIn("plate-check", (self.root / "Dockerfile").read_text())


TRACE = (
    b"width 0x1.703dcp+18 0x1.8221p-2 0x1.99999ap-3 0x1.ae1452p-2\n"
    b"wall 0x1.ae1452p-2 0x1.34e734p-4 0x1.2eb99e7ae147bp-4 0x1.306f44c51635dp+13\n"
    b"wipe 0x1.306f44c51635dp+13\n"
)


class NativeResults(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.root / "identity.sha256").write_bytes(check.LOCKS["amd64"].read_bytes())
        self.base = self.root / "pair"
        self.base.with_suffix(".json").write_bytes(b'{"private":"profile"}')
        self.settings = check.gate.sha(b'{"private":"profile"}')
        self.base.with_suffix(".stl").write_bytes(b"first")
        self.base.with_suffix(".moved.stl").write_bytes(b"second")
        self.base.with_suffix(".gcode.warnings").write_bytes(b"1000C001\n")
        self.trace = self.base.with_suffix(".trace")
        self.trace.write_bytes(TRACE)
        self.gcode = self.base.with_suffix(".gcode")
        self.gcode.write_bytes(
            b"; HEADER_BLOCK_START\n; generated by OrcaSlicer 2.5.5 on 2026-12-30 at 10:00:00\nG1 X1\n"
        )
        self.boxes = {".stl": check.gate.sha(b"first"), ".moved.stl": check.gate.sha(b"second")}
        self.size = self.gcode.stat().st_size
        self.digest = check.capacity.native_digest(self.gcode)
        self.diagnostics = self.enterContext(redirect_stderr(io.StringIO()))

    def plate(self):
        return check.plate(self.root, "pair", self.boxes, self.settings, self.size, self.digest)

    def test_pair_trace_matches_whole_tuples_not_just_rounded_feeds(self):
        self.trace.write_bytes(
            TRACE + TRACE.replace(b"0x1.306f44c51635dp+13", b"0x1.306f46bdae2d6p+13")
            + b"width 0x1.703dcp+18 0x1.8221p-2 0x1.99999ap-3 0x1.ae145p-2\n"
            + b"wall 0x1.ae145p-2 0x1.34e732p-4 0x1.2eb99c851eb85p-4 0x1.c8a6ea1c85442p+13\n"
            + b"wipe 0x1.c8a6e727a150cp+13\n"
            + b"::error::private\n"
        )
        self.plate()
        lines = self.diagnostics.getvalue().splitlines()
        counts, = [json.loads(s.removeprefix("pair trace ")) for s in lines if s.startswith("pair trace ")]
        self.assertEqual(counts["width"], {"fused": 2, "separate": 1})
        self.assertEqual(counts["wallFlow"], {"fused": 2, "separate": 1})
        self.assertEqual(counts["wall"], {"fused12": 1, "separate18": 1, "other": 1})
        self.assertEqual(counts["wipe"], {"fused12": 1, "separate12": 1, "fused18": 1})
        self.assertEqual(counts["unclassified"], 1)
        self.assertNotIn("private", self.diagnostics.getvalue())
        self.assertNotIn("0x1.", self.diagnostics.getvalue())

    def test_pair_trace_is_bounded_and_malformed_evidence_is_not_printed(self):
        for bad in (TRACE * 2000, TRACE.split(b"wipe")[0], TRACE + b"wipe private\n",
                    TRACE + b"wall 0x1p+0\n", TRACE + b"wipe 0x1p+9999\n"):
            self.trace.write_bytes(bad)
            with self.assertRaisesRegex(ValueError, "trace"):
                self.plate()
        self.assertNotIn("private", self.diagnostics.getvalue())
        self.assertNotIn("pair trace ", self.diagnostics.getvalue())

    def test_each_plate_needs_its_own_independent_settings_pin(self):
        measured = self.plate()
        self.assertTrue(measured["settingsVerified"])
        self.assertNotEqual(check.controls()["pair"][1], check.controls()["nine"][1])
        self.assertEqual(check.controls()["pair"][1], check.PAIR_SETTINGS)
        self.assertEqual(measured["warnings"], ["1000C001"])
        self.assertEqual(measured["meshes"], list(self.boxes.values()))
        self.assertNotIn("profile", json.dumps(measured) + self.diagnostics.getvalue())
        with self.assertRaisesRegex(ValueError, "settings: expected"):
            check.plate(self.root, "pair", self.boxes, check.compare.CLI, self.size, self.digest)
        with patch.object(check, "OUTPUT_LIMIT", self.size - 1), self.assertRaisesRegex(ValueError, "out of bounds"):
            self.plate()

    def test_complete_receipt_keeps_blocked_status_and_distinct_settings_evidence(self):
        for suffix in (".stl", ".json", ".gcode", ".gcode.warnings"):
            (self.root / f"nine{suffix}").write_bytes(self.base.with_suffix(suffix).read_bytes())
        cases = {
            "pair": (self.boxes, self.settings, self.size, self.digest),
            "nine": ({".stl": self.boxes[".stl"]}, check.gate.sha(b'{"private":"profile"}'), self.size, self.digest),
        }
        with patch.object(check, "controls", return_value=cases), redirect_stdout(io.StringIO()) as output:
            check.report(self.root, "amd64")
        report = json.loads(output.getvalue())
        self.assertEqual(report["status"], "blocked")
        self.assertEqual(report["platform"], "linux/amd64")
        self.assertEqual(report["executable"], DRIVER)
        self.assertTrue(report["pair"]["settingsVerified"])
        self.assertTrue(report["nine"]["settingsVerified"])
        self.assertNotIn("profile", output.getvalue())

    def test_drift_does_not_expose_raw_content(self):
        for suffix, change, reason in (
            (".json", b'{"private":"unexpected-text"}', "settings"),
            (".stl", b"other", "meshes"), (".moved.stl", b"first", "meshes"),
            (".gcode.warnings", b"unexpected-text\n", "warning SHA-256"),
            (".gcode", self.gcode.read_bytes().replace(b"G1 X1", b"G1 X2"), "normalized"),
            (".gcode", self.gcode.read_bytes() + b"G1 X3", "bytes"),
        ):
            path = self.base.with_suffix(suffix)
            original = path.read_bytes()
            path.write_bytes(change)
            self.diagnostics.seek(0)
            self.diagnostics.truncate()
            with self.subTest(suffix=suffix), self.assertRaisesRegex(ValueError, reason):
                self.plate()
            self.assertEqual("native stream " in self.diagnostics.getvalue(), suffix == ".gcode")
            self.assertEqual("pair trace " in self.diagnostics.getvalue(), suffix == ".gcode")
            self.assertNotIn("G1 X", self.diagnostics.getvalue())
            self.assertNotIn("unexpected-text", self.diagnostics.getvalue())
            path.write_bytes(original)

    def test_no_receipt_for_a_partial_plate_or_wrong_driver(self):
        with redirect_stdout(io.StringIO()) as output:
            with self.assertRaises(ValueError) as error:
                check.report(self.root, "amd64")
            self.assertIn("pair reference", str(error.exception))
            self.assertIn("nine reference", str(error.exception))
            (self.root / "identity.sha256").write_bytes(b"other driver")
            with self.assertRaisesRegex(ValueError, "wrong native"):
                check.report(self.root, "amd64")
        self.assertEqual(output.getvalue(), "")

    def test_portable_receipt_requires_its_own_build_and_both_original_exports(self):
        identity = self.root / "identity.sha256"
        for wrong in (check.LOCKS["amd64"], portable.LOCKS["arm64"]):
            identity.write_bytes(wrong.read_bytes())
            with self.assertRaisesRegex(ValueError, "portable identities"):
                portable.report(self.root, "amd64")
        identity.write_bytes(portable.LOCKS["amd64"].read_bytes())
        with patch.object(check, "plate", return_value={}) as plate, redirect_stdout(io.StringIO()) as output:
            portable.report(self.root, "amd64")
        receipt = json.loads(output.getvalue())
        self.assertEqual(receipt["status"], "blocked")
        self.assertEqual(receipt["variant"], "portable")
        self.assertNotEqual(receipt["executable"], DRIVER)
        self.assertEqual([call.args for call in plate.call_args_list],
                         [(self.root, key, *args) for key, args in check.controls().items()])
        with (
            patch.object(check, "plate", side_effect=ValueError("normalized")),
            redirect_stdout(io.StringIO()) as output, self.assertRaises(ValueError) as error,
        ):
            portable.report(self.root, "amd64")
        self.assertIn("pair", str(error.exception))
        self.assertIn("nine", str(error.exception))
        self.assertEqual(output.getvalue(), "")
