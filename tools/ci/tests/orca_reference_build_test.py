"""Exercise the two non-executing pair/nine builds with a digest-only exporter."""

import os
import subprocess
import tempfile
import unittest
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

reference = import_module("engines.orca-adapter.reference_build")
ARM = reference.capacity.NATIVE
PROPOSAL = "3" * 64


class ReferenceBuild(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.stub("uname", 'test "$1" = -sm\necho "$HOST_MACHINE"')
        self.stub("docker", """
case "$1" in
    info) echo "$DAEMON"; exit ;;
    buildx) test "$2" = build; echo "$*" > "$LOG/build" ;;
    *) touch "$LOG/unexpected"; exit 16 ;;
esac
for arg in "$@"; do
    case "$arg" in
        type=local,dest=*) out=${arg#type=local,dest=} ;;
        recipe=*) stage=${arg#recipe=} ;;
    esac
done
cp "$stage/Dockerfile" "$stage/CMakeLists.txt" "$LOG/"
mkdir "$out"
cp "$LOG/identities" "$out/identity.sha256"
""")
        for command in ("bun", "bunx", "node"):
            self.stub(command, 'touch "$LOG/unexpected"; exit 17')

    def stub(self, name, body):
        path = self.root / name
        path.write_text("#!/bin/sh\nset -eu\n" + body)
        path.chmod(0o755)

    def build(self, arch, digest, *extra, **changes):
        machine = "aarch64" if arch == "arm64" else "x86_64"
        env = {
            **os.environ, "PATH": f"{self.root}:{os.environ['PATH']}", "LOG": str(self.root),
            "GITHUB_ACTIONS": "true", "RUNNER_OS": "Linux",
            "RUNNER_ARCH": "ARM64" if arch == "arm64" else "X64",
            "HOST_MACHINE": f"Linux {machine}", "DAEMON": f"linux/{arch}", **changes,
        }
        records = "".join(f"{'1' * 64}  {name}\n" for name in reference.FILES[:-1])
        (self.root / "identities").write_text(records + f"{digest}  native-build/reference\n")
        return subprocess.run(
            ["sh", reference.HERE / "build.sh", f"--{arch}-reference-build", *extra],
            env=env, capture_output=True, text=True,
        )

    def test_both_native_builds_stop_at_the_same_link(self):
        for arch, digest, label in (
            ("amd64", PROPOSAL, "Proposed AMD64"),
            ("arm64", ARM, "Verified ARM64"),
        ):
            with self.subTest(arch=arch):
                run = self.build(arch, digest)
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertEqual(run.stdout, f"{digest}  native-build/reference\n")
                self.assertIn(label, run.stderr)
                self.assertIn("engine/reference.cpp", run.stderr)
                self.assertIn("native-build/build.ninja", run.stderr)
                self.assertFalse((self.root / "unexpected").exists())
                self.assert_recipe(arch)

    def assert_recipe(self, arch):
        platform = f"linux/{arch}"
        machine, image, elf = reference.TARGETS[platform]
        self.assertIn(f"--platform {platform} --target plate-identity", (self.root / "build").read_text())
        cmake = (self.root / "CMakeLists.txt").read_text()
        self.assertIn(f'CMAKE_SYSTEM_PROCESSOR STREQUAL "{machine}"', cmake)
        self.assertIn("-fsigned-char -ffp-contract=off", cmake)
        recipe = (self.root / "Dockerfile").read_text()
        self.assertIn(f"FROM emscripten/emsdk@sha256:{image} AS deps", recipe)
        self.assertIn(f'test "$BUILDPLATFORM" = {platform}', recipe)
        self.assertEqual(recipe.count(f"--target={machine}-linux-gnu"), 2)
        self.assertIn(elf, recipe)
        self.assertIn('-DCMAKE_CXX_FLAGS_RELEASE="-O2 -DNDEBUG"', recipe)
        self.assertEqual(recipe.count("-ffp-contract=on"), 3)
        self.assertIn("initialize.patch trace.patch", recipe)
        self.assertIn("git apply --unidiff-zero fillet.patch", recipe)
        self.assertIn('Path("reference.patch").read_bytes()', recipe)
        self.assertIn("cmake --build native-build --target reference -j1", recipe)
        self.assertTrue(recipe.endswith("FROM scratch AS plate-identity\nCOPY --from=plate-native /identity.sha256 /\n"))
        for forbidden in ("timeout", "CMD ", "ENTRYPOINT ", "verify.py", "--from=meshes", "reference.sha256"):
            self.assertNotIn(forbidden, recipe)
        for line in recipe.splitlines():
            if "native-build/reference" in line:
                self.assertRegex(line, r"(sha256sum|readelf -h) .*native-build/reference")

    def test_wrong_host_and_extra_modes_stop_before_build(self):
        for changes in (
            {"RUNNER_ARCH": "ARM64"}, {"DAEMON": "linux/arm64"}, {"HOST_MACHINE": "Linux aarch64"},
        ):
            run = self.build("amd64", PROPOSAL, **changes)
            self.assertEqual(run.returncode, 2, run.stderr)
        for arg in ("--reference", "--capacity", "APP", "--amd64"):
            self.assertEqual(self.build("arm64", ARM, arg).returncode, 2)
        self.assertFalse((self.root / "build").exists())
        self.assertFalse((self.root / "unexpected").exists())

    def test_refuse_drift_reuse_or_malformed_proposal(self):
        for arch, value in (("arm64", PROPOSAL), ("amd64", ARM), ("amd64", "short")):
            run = self.build(arch, value)
            self.assertNotEqual(run.returncode, 0)
            self.assertEqual(run.stdout, "")
            if arch == "arm64":
                self.assertIn(PROPOSAL, run.stderr)
        with patch.object(reference, "WIPE", "0" * 64), self.assertRaisesRegex(ValueError, "digest"):
            reference.stage("linux/amd64", self.root)

    def test_incomplete_or_duplicate_provenance_is_not_a_proposal(self):
        path = self.root / "identity.sha256"
        rows = [f"{PROPOSAL}  {name}\n" for name in reference.FILES]
        for bad in (rows[1:], rows + rows[-1:], rows[:-1], rows[::-1]):
            path.write_text("".join(bad))
            with self.assertRaisesRegex(ValueError, "reference identities"):
                reference.report("linux/amd64", path)
