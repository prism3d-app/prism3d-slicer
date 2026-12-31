"""The inverse arithmetic experiment is not an alternate native reference."""

import hashlib
import json
import os
import subprocess
import tempfile
import unittest
from contextlib import chdir
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

probe = import_module("engines.orca-adapter.fma_build")
reference = import_module("engines.orca-adapter.reference_check")


class FmaBuild(unittest.TestCase):
    def test_only_selected_function_definitions_gain_a_target(self):
        for unit, names in probe.FUNCTIONS.items():
            original = "\n" + "\n".join(f"{name}float a) {{ return a; }}" for name in names)
            for target in ("avx", "fma"):
                updated = probe.specialize(original, unit, target)
                prefix = f'__attribute__((target("{target}"))) '
                self.assertEqual(updated.count(prefix), len(names))
                self.assertEqual(updated.replace(prefix, ""), original)
            for bad in (original + "\n" + original, "not the source"):
                with self.assertRaises(ValueError):
                    probe.specialize(bad, unit, "fma")
            with self.assertRaises(ValueError):
                probe.specialize(original, unit, "native")

    def test_only_real_single_precision_fma_instructions_count(self):
        text = """
00000000 <vfmadd132ss>:
  04: vfmadd231ss %xmm1,%xmm0,%xmm2
  08: vfnmadd132ss %xmm0,%xmm1,%xmm2
  10: vfmsub213ss %xmm1,%xmm0,%xmm2
  14: vfmadd132sd %xmm1,%xmm0,%xmm2
  18: vmulss %xmm0,%xmm1,%xmm2
  1c: call 0 <vfmadd231ss>
"""
        self.assertEqual(probe.scalar_count(text), 3)

    def test_object_must_follow_its_own_switch_including_avx_control(self):
        rows = {}
        for mode, targets in probe.MODES.items():
            rows[mode] = {
                unit: [hashlib.sha256((unit + target).encode()).hexdigest(), int(target == "fma")]
                for unit, target in zip(probe.FUNCTIONS, targets, strict=True)
            }
        probe.check_objects(rows)
        unit = "Flow.cpp"
        for mode, wrong in (("both", rows["base"][unit]), ("flow", ["1" * 64, 1]),
                            ("avx", ["1" * 64, 2]), ("base", ["1" * 64, 1])):
            with patch.dict(rows[mode], {unit: wrong}), self.assertRaises(ValueError):
                probe.check_objects(rows)

    def test_matrix_rebuilds_from_the_original_sources_without_running_a_driver(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(chdir(root))
        probe.SOURCE.mkdir(parents=True)
        probe.contraction.BUILD.mkdir()
        pins = {}
        for unit, names in probe.FUNCTIONS.items():
            path = probe.SOURCE / unit
            path.write_text("\n" + "\n".join(names))
            pins[unit] = probe.contraction.digest(path)
        for unit in probe.contraction.UNITS:
            (probe.contraction.BUILD / (unit + ".o")).write_text("base")
        probe.contraction.DRIVER.write_text("base")
        self.enterContext(patch.dict(probe.PINS, pins))
        self.enterContext(patch.object(probe.subprocess, "run", side_effect=self.compile))
        self.enterContext(patch.object(probe.subprocess, "check_output", side_effect=self.disassemble))
        probe.build()
        records = json.loads(Path("fma.json").read_bytes())
        probe.check_objects(records)
        self.assertEqual({k: [v[u][1] for u in probe.FUNCTIONS] for k, v in records.items()}, {
            "base": [0, 0], "width": [1, 0], "both": [1, 1], "flow": [0, 1], "avx": [0, 0],
        })
        self.assertEqual(len(Path("fma.sha256").read_text().splitlines()), 5)
        with self.assertRaisesRegex(ValueError, "changed source"):
            probe.sources()

    def compile(self, command, *, check):
        self.assertEqual(command, ["cmake", "--build", probe.contraction.BUILD, "--target", "reference", "-j1"])
        self.assertTrue(check)
        targets = []
        for unit in probe.FUNCTIONS:
            data = (probe.SOURCE / unit).read_text()
            target = next((t for t in ("fma", "avx") if f'target("{t}")' in data), "base")
            (probe.contraction.BUILD / (unit + ".o")).write_text(target)
            targets.append(target)
        probe.contraction.DRIVER.write_text(" ".join(targets))

    def disassemble(self, command, *, text):
        self.assertTrue(text)
        self.assertEqual(command[:3], ["objdump", "-d", "--no-show-raw-insn"])
        return "  02: vfmadd231ss %xmm0,%xmm1,%xmm2" if command[-1].read_text() == "fma" else ""

    def test_reject_extra_modes_and_wrong_host_then_stage_only_the_locked_build(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for name, body in (
            ("uname", "echo Linux x86_64"),
            ("docker", """
if [ "$1" = info ]; then echo linux/amd64; exit; fi
test "$2" = build
echo "$*" > "$LOG/build"
for arg in "$@"; do
    case "$arg" in recipe=*) cp "${arg#recipe=}/Dockerfile" "$LOG/recipe" ;; esac
done
exit 17
"""),
        ):
            path = root / name
            path.write_text("#!/bin/sh\nset -eu\n" + body)
            path.chmod(0o755)
        command = ["sh", "engines/orca-adapter/fma-build.sh"]
        env = {**os.environ, "PATH": f"{root}:{os.environ['PATH']}", "LOG": str(root),
               "RUNNER_ARCH": "X64", "RUNNER_OS": "Linux"}
        for args, cpu in ((["both"], "X64"), ([], "ARM64")):
            run = subprocess.run([*command, *args], env={**env, "RUNNER_ARCH": cpu}, capture_output=True)
            self.assertEqual(run.returncode, 2)
        self.assertFalse((root / "build").exists())
        run = subprocess.run(command, env=env, capture_output=True)
        self.assertEqual(run.returncode, 17, run.stderr)
        self.assertIn("--platform linux/amd64 --target fma-identities", (root / "build").read_text())
        base, extra = (root / "recipe").read_bytes().split(b"\nFROM plate-native AS fma-build")
        self.assertEqual(hashlib.sha256(base).hexdigest(), reference.RECIPES["amd64"])
        self.assertLess(extra.index(b"sha256sum -c"), extra.index(b"python3 -B fma_build.py"))
        for token in (b"timeout ", b".stl", b"-mfma", b"fused.patch", b"geometry.patch"):
            self.assertNotIn(token, extra)
        self.assertNotIn(b"reference", extra.split(b"FROM scratch")[-1])
