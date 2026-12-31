"""Build-only controls for the baseline-CPU arithmetic candidate."""

import hashlib
import os
import platform
import subprocess
import tempfile
import unittest
from contextlib import chdir
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

from tools.ci.orca_cli.channel.decisions import grid
from tools.ci.orca_cli.wipe.width import outer_wall

portable = import_module("engines.orca-adapter.portable_build")
reference = import_module("engines.orca-adapter.reference_check")


class PortableBuild(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_exactly_the_three_width_sites_and_one_spacing_site(self):
        for unit, (before, after, count) in portable.RULES.items():
            original = ("// untouched\n" + before + "\n") * count
            result = portable.rewrite(unit, original)
            self.assertEqual(result.count("std::fmaf("), count)
            self.assertEqual(result.replace(after, before), original)
            for bad in (result, original + before, original.replace(before, "", 1)):
                with self.assertRaises(ValueError):
                    portable.rewrite(unit, bad)

    def test_candidate_expressions_round_once_even_without_compiler_contraction(self):
        width = portable.RULES["VariableWidth.cpp"][1]
        spacing = portable.RULES["Flow.cpp"][1]
        source = f"""
#include <cmath>
#include <cstdio>
constexpr double PI = 3.141592653589793238;
template<class T> T unscale(double w) {{ return T(w) * T(1e-6); }}
struct Flow {{ float h; float height() const {{ return h; }} }};
float convert(double w, Flow flow) {{ return {width}; }}
float pitch(float width, float height) {{ return {spacing}; }}
int main() {{
    volatile float height = 0.2f;
    std::printf("%a %a\\n", convert(377079, {{height}}), pitch(.45f, height));
}}
"""
        output = self.root / "rounding"
        flags = ["-mno-fma", "-mno-avx"] if platform.machine() == "x86_64" else []
        subprocess.run(
            ["c++", "-std=c++17", "-O2", "-ffp-contract=off", *flags, "-x", "c++", "-", "-o", output],
            input=source, text=True, check=True,
        )
        observed = subprocess.check_output([output], text=True).split()
        self.assertEqual(list(map(float.fromhex, observed)), [outer_wall(True)[0][-1], grid(True)[0]])

    def test_no_amd64_hardware_fma_or_missing_library_call(self):
        for instructions, symbols in (("  0: vfmadd132ss %xmm1,%xmm2,%xmm3", " U fmaf\n"),
                                      ("  0: vfnmadd213sd %xmm1,%xmm2,%xmm3", " U fmaf\n"),
                                      ("  0: mulss %xmm1,%xmm2", " U fma\n")):
            with self.assertRaises(ValueError):
                portable.check_codegen("amd64", instructions, symbols)
        portable.check_codegen("amd64", "  0: call 5", " U fmaf\n")
        portable.check_codegen("arm64", "  0: fmadd s0, s1, s2, s3", "")
        with self.assertRaises(ValueError):
            portable.check_codegen("arm64", "  0: fmul s0, s1, s2", "")

    def test_manifest_identifies_the_rebuilt_objects_sources_and_driver(self):
        self.enterContext(chdir(self.root))
        portable.fma_build.SOURCE.mkdir(parents=True)
        pins = {}
        for name, (before, _, count) in portable.RULES.items():
            source = portable.fma_build.SOURCE / name
            source.write_text((before + "\n") * count)
            pins[name] = portable.contraction.digest(source)
        self.enterContext(patch.dict(portable.fma_build.PINS, pins))
        Path("engine").mkdir()
        config = Path("engine/CMakeLists.txt")
        units = portable.contraction.UNITS
        config.write_text("".join(f"/{name} -ffp-contract=on\n" for name in units))
        self.enterContext(patch.object(portable.subprocess, "run", side_effect=self.relink))
        self.enterContext(patch.object(portable, "inspect", return_value={"fmafImport": True, "fusedInstructions": 0}))
        portable.build("amd64")
        manifest = Path("portable.sha256")
        records = reference.build.provenance.pins(manifest)
        self.assertEqual(len(records), 8)
        self.assertEqual(list(records)[-1], "native-build/reference")
        for name, digest in records.items():
            self.assertEqual(portable.contraction.digest(Path(name)), digest)
        self.assertEqual(config.read_text().count("-ffp-contract=off"), 2)
        self.assertIn("/clipper.engine.cpp -ffp-contract=on", config.read_text())
        with self.assertRaisesRegex(ValueError, "changed source"):
            portable.build("amd64")

    def relink(self, command, *, check):
        build = portable.contraction.BUILD
        self.assertEqual(command, ["cmake", "--build", build, "--target", "reference", "-j1"])
        self.assertTrue(check)
        build.mkdir()
        for unit in portable.contraction.UNITS:
            (build / (unit + ".o")).write_text(unit)
        (build / "build.ninja").write_text("plan")
        portable.contraction.DRIVER.write_text("not executable")

    def test_native_host_selects_the_matching_verified_baseline_without_launch(self):
        for name, body in (
            ("uname", 'echo "Linux $MACHINE"'),
            ("docker", """
if [ "$1" = info ]; then echo "linux/$CPU"; exit; fi
test "$2" = build
echo "$*" > "$LOG/build"
for arg in "$@"; do
    case "$arg" in recipe=*) cp "${arg#recipe=}/Dockerfile" "$LOG/recipe" ;; esac
done
exit 17
"""),
        ):
            path = self.root / name
            path.write_text("#!/bin/sh\nset -eu\n" + body)
            path.chmod(0o755)
        command = ["sh", "engines/orca-adapter/portable-build.sh"]
        for arch, machine, runner in (("amd64", "x86_64", "X64"), ("arm64", "aarch64", "ARM64")):
            env = {**os.environ, "PATH": f"{self.root}:{os.environ['PATH']}", "LOG": str(self.root),
                   "RUNNER_OS": "Linux", "RUNNER_ARCH": runner, "CPU": arch, "MACHINE": machine}
            for args, changes in ((["APP"], {}), ([], {"RUNNER_ARCH": "wrong"}), ([], {"CPU": "other"})):
                run = subprocess.run([*command, *args], env={**env, **changes}, capture_output=True)
                self.assertEqual(run.returncode, 2)
            self.assertFalse((self.root / "build").exists())
            run = subprocess.run(command, env=env, capture_output=True)
            self.assertEqual(run.returncode, 17, run.stderr)
            build = self.root / "build"
            self.assertIn(f"--platform linux/{arch} --target portable-identities", build.read_text())
            build.unlink()
            base, extra = (self.root / "recipe").read_bytes().split(b"\nFROM plate-native AS portable-build")
            self.assertEqual(hashlib.sha256(base).hexdigest(), reference.RECIPES[arch])
            self.assertLess(extra.index(b"sha256sum -c"), extra.index(b"python3 -B portable_build.py"))
            for token in (b"timeout ", b".stl", b"-mfma", b"fma_cpu", b"fused.patch", b"geometry.patch"):
                self.assertNotIn(token, extra)
            self.assertNotIn(b"reference", extra.split(b"FROM scratch")[-1])
