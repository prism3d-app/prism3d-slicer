"""Exercise the build-only intervention without executing a slicer."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

matrix = import_module("engines.orca-adapter.contraction")
reference = import_module("engines.orca-adapter.reference_check")


class Contraction(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.cmake = (reference.build.HERE / "reference.Dockerfile").read_text()
        self.cmake += (reference.build.provenance.CLI / "wipe/Dockerfile.append").read_text()

    def test_full_matrix_changes_just_one_setting_per_relink(self):
        previous = self.cmake
        self.assertEqual(matrix.MODES[0], "111")
        self.assertEqual(set(matrix.MODES), {f"{i:03b}" for i in range(8)})
        for mode in matrix.MODES:
            source = matrix.configure(self.cmake, mode)
            changes = [(a, b) for a, b in zip(previous.splitlines(), source.splitlines(), strict=True) if a != b]
            self.assertEqual(len(changes), int(mode != "111"))
            self.assertEqual(source.replace("contract=off", "contract=on"), self.cmake)
            previous = source
        for changed in (self.cmake * 2, self.cmake.replace("Flow.cpp", "Other.cpp")):
            with self.assertRaises(ValueError):
                matrix.configure(changed, "000")

    def test_count_instructions_not_names_or_ordinary_products(self):
        assembly = """
00000000 <fmadd>:
  14:  fmadd s0, s1, s2, s3
  18:  fmul d0, d2, d3
  1c:  fmsub d0, d1, d2, d3
  20:  fmla v0.4s, v1.4s, v2.4s
  24:  bl 0 <fma>
"""
        self.assertEqual(matrix.fused_count(assembly), 3)

    def test_object_isolation(self):
        rows = {}
        for mode in matrix.MODES:
            rows[mode] = {
                unit: (hashlib.sha256((unit + bit).encode()).hexdigest(), int(bit))
                for unit, bit in zip(matrix.UNITS, mode, strict=True)
            }
        matrix.check_objects(rows)
        unit = next(iter(matrix.UNITS))
        for wrong in (("0" * 64, 1), rows["000"][unit], (rows["111"][unit][0], 0)):
            with patch.dict(rows["111"], {unit: wrong}), self.assertRaises(ValueError):
                matrix.check_objects(rows)

    def test_relink_and_inspect_every_variant_without_executing_the_driver(self):
        (self.root / "engine").mkdir()
        (self.root / "engine/CMakeLists.txt").write_text(self.cmake)
        (self.root / matrix.BUILD).mkdir()
        for unit in matrix.UNITS:
            (self.root / matrix.BUILD / f"{unit}.o").write_text("1")
        (self.root / matrix.DRIVER).write_text("111")
        self.stub("cmake", """
test "$*" = "--build native-build --target reference -j1"
for unit in VariableWidth.cpp Flow.cpp clipper.engine.cpp; do
    bit=0
    if grep -F "/$unit " engine/CMakeLists.txt | grep -q 'contract=on'; then bit=1; fi
    printf %s "$bit" > "native-build/$unit.o"
done
cat native-build/VariableWidth.cpp.o native-build/Flow.cpp.o native-build/clipper.engine.cpp.o > native-build/reference
""")
        self.stub("objdump", """
test "$1 $2" = "-d --no-show-raw-insn"
if [ "$(cat "$3")" = 1 ]; then echo '  4: fmadd s1, s2, s3, s4'; fi
""")
        subprocess.run(
            [sys.executable, "-B", matrix.__file__], cwd=self.root, check=True,
            env={**os.environ, "PATH": f"{self.root}:{os.environ['PATH']}"},
        )
        objects = json.loads((self.root / "objects.json").read_bytes())
        matrix.check_objects(objects)
        pins = reference.build.provenance.pins(self.root / "matrix.sha256")
        self.assertEqual(list(pins), [f"matrix/{mode}" for mode in matrix.MODES])
        for mode in matrix.MODES:
            path = f"matrix/{mode}"
            self.assertEqual((self.root / path).read_text(), mode)
            self.assertEqual(pins[path], hashlib.sha256(mode.encode()).hexdigest())

    def stub(self, name, body):
        path = self.root / name
        path.write_text("#!/bin/sh\nset -eu\n" + body)
        path.chmod(0o755)

    def test_build_starts_from_verified_recipe_and_exports_no_binary(self):
        self.stub("uname", "echo Linux aarch64")
        self.stub("docker", """
if [ "$1" = info ]; then echo linux/arm64; exit; fi
test "$2" = build
echo "$*" > "$LOG/build"
for arg in "$@"; do
    case "$arg" in recipe=*) cp "${arg#recipe=}/Dockerfile" "$LOG/recipe" ;; esac
done
exit 17
""")
        command = ["sh", "engines/orca-adapter/contraction-build.sh"]
        env = {**os.environ, "PATH": f"{self.root}:{os.environ['PATH']}", "LOG": str(self.root),
               "RUNNER_ARCH": "ARM64", "RUNNER_OS": "Linux"}
        for args, cpu in ((["--amd64"], "ARM64"), ([], "X64")):
            run = subprocess.run([*command, *args], env={**env, "RUNNER_ARCH": cpu}, capture_output=True)
            self.assertEqual(run.returncode, 2)
        self.assertFalse((self.root / "build").exists())
        run = subprocess.run(command, env=env, capture_output=True)
        self.assertEqual(run.returncode, 17, run.stderr)
        self.assertIn("--platform linux/arm64 --target contraction-identities", (self.root / "build").read_text())
        recipe = (self.root / "recipe").read_bytes()
        base, extra = recipe.split(b"\nFROM plate-native AS contraction-build")
        self.assertEqual(hashlib.sha256(base).hexdigest(), reference.RECIPES["arm64"])
        self.assertLess(extra.index(b"sha256sum -c"), extra.index(b"python3 -B contraction.py"))
        self.assertNotIn(b"timeout ", recipe)
        self.assertNotIn(b".stl", recipe)
        self.assertNotIn(b"reference", extra.split(b"FROM scratch")[-1])
