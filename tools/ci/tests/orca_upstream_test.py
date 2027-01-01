"""Exercise the staged recipes, not just the checked-in Dockerfile fragments."""

import hashlib
import os
import re
import shutil
import subprocess
import unittest
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from engines.orca import inputs
from qualification.comparisons.provenance import pins

artifacts = import_module("engines.orca-adapter.artifacts")
kernel = import_module("engines.orca-adapter.kernel")
build = import_module("engines.orca-adapter.upstream")
evidence = import_module("engines.orca-adapter.evidence")


class KernelBoundary(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))

    def test_read_finished_file_through_real_bounded_writer(self):
        executable = self.root / "read-final"
        subprocess.run([
            "c++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-pedantic",
            "-Ifamilies/slic3r", build.HERE / "final_output_test.cpp", "-o", executable,
        ], check=True)
        subprocess.run([executable, self.root / "plate.gcode"], check=True)

    def test_reviewed_build_support(self):
        # Detect inline rewrites in retained recipes as well as patch files.
        support = pins(Path("tools/ci/kernel-inputs.sha256"))
        for name, digest in support.items():
            inputs.verified(Path(name), digest)
        self.assertEqual(
            {str(path) for path in Path("engines/orca/tbb").rglob("*") if path.is_file()},
            {name for name in support if name.startswith("engines/orca/tbb/")},
        )
        recipes = {str(path) for path in Path("engines").rglob("*Dockerfile*") if path.is_file()}
        # The proof's standalone recipe already has its own pin in amd64.stage.
        self.assertEqual(recipes, {name for name in support if "Dockerfile" in name}
                         | {"engines/orca/Dockerfile"})

    def test_reviewed_patch_inventory_and_targets(self):
        base = Path("engines/orca")
        prusa_port = Path("engines/prusaslicer/threaded/engine/headless-wasm.patch")
        expected = {base / name for name in inputs.PATCHES} | set(build.PATCHES) | {prusa_port}
        actual = {path for folder in ("engines", "tools/ci", "qualification")
                  for path in Path(folder).rglob("*.patch")}
        self.assertEqual(actual, expected)
        for path in actual:
            targets = re.findall(r"^(?:--- a/|\+\+\+ b/)(.+)$", path.read_text(), re.M)
            self.assertTrue(targets, path)
            if path == prusa_port:
                self.assertEqual(set(targets), {
                    "CMakeLists.txt", "build-utils/CMakeLists.txt", "src/CMakeLists.txt",
                    "src/libslic3r/Platform.cpp", "src/libslic3r/Platform.hpp",
                    "src/libslic3r/Utils/DirectoriesUtils.cpp",
                })
                continue
            for target in targets:
                self.assertNotIn("..", Path(target).parts)
                if path in build.PATCHES:
                    self.assertTrue(target.startswith("engine/bridge/") or target == "engine/reference.cpp", path)
                else:
                    self.assertTrue(target.startswith(("engine/", "prefix-st/include/CGAL/")), path)

    def test_both_hosts_mount_the_pinned_source_read_only(self):
        for platform, (machine, elf) in build.TARGETS.items():
            for kind in ("native", "wasm"):
                with self.subTest(platform=platform, kind=kind):
                    build.stage(kind, platform, self.root)
                    recipe = (self.root / "Dockerfile").read_text()
                    self.assertIn(f'test "$BUILDPLATFORM" = {platform}', recipe)
                    self.assertIn(f"emsdk@sha256:{build.amd64.IMAGES[platform]}", recipe)
                    stages = recipe.split("FROM deps AS configured\n")[1]
                    self.assertIn("kernel.py source", stages)
                    self.assertIn(f"kernel.py {kind}", stages)
                    for line in stages.splitlines():
                        if line.startswith("RUN "):
                            self.assertTrue(line.startswith(f"RUN --network=none {build.MOUNT} "), line)
                    self.check_inputs(stages, kind, machine, elf)

    def check_inputs(self, stages, kind, machine, elf):
        allowed = {"core.patch", "u1.patch", "initialize.patch"}
        if kind == "native":
            allowed.update(("dependencies.patch", "metadata.patch", "reference.patch"))
            self.assertIn(f"--target={machine}-linux-gnu", stages)
            self.assertIn(elf, stages)
            self.assertIn("set(ORCA_LIBSLIC3R_PATCHED)", stages)
            self.assertNotIn("emcmake cmake", stages)
            self.assertNotIn("ffp-contract", (self.root / "CMakeLists.txt").read_text())
            self.assertNotIn("module.cpp", stages)
        else:
            allowed.update(("resolved.patch", "session.patch"))
            self.assertIn("FROM plate-inputs AS plate-core", stages)
            self.assertNotIn("native-build", stages)
            self.assertNotIn("set(ORCA_LIBSLIC3R_PATCHED)", stages)
        self.assertEqual(set(re.findall(r"[\w-]+\.patch", stages)), allowed)
        self.assertNotRegex(stages, r"git apply|ffp-contract|orca/src/|FROM (geometry|smoke|worker)")

    def test_drift_blocks_staging_and_source_validation(self):
        with patch.dict(build.PATCHES, {build.HERE / "resolved.patch": "0" * 64}):
            with self.assertRaisesRegex(ValueError, "digest"):
                build.stage("wasm", "linux/arm64", self.root)
        self.assertFalse((self.root / "Dockerfile").exists())
        source = self.root / "orca"
        source.mkdir()
        unit = source / "unit.cpp"
        unit.write_bytes(b"original")
        with patch.object(kernel, "TREE", kernel.tree_digest(source)):
            kernel.verify(self.root, "native")
            unit.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "source tree"):
                kernel.verify(self.root, "native")
            unit.write_bytes(b"original")
            (source / "extra").symlink_to(unit)
            with self.assertRaisesRegex(ValueError, "source tree"):
                kernel.verify(self.root, "native")

    def test_only_the_exact_wasm_reverse_loop_exception_is_allowed(self):
        unit = self.root / "libslic3r/patched" / kernel.ARACHNE
        unit.parent.mkdir(parents=True)
        unit.write_bytes(b"reviewed")
        with patch.object(kernel, "WASM_COPY", hashlib.sha256(b"reviewed").hexdigest()):
            kernel.check_generated(self.root, True)
            with self.assertRaises(ValueError):
                kernel.check_generated(self.root, False)
            unit.write_bytes(b"drift")
            with self.assertRaises(ValueError):
                kernel.check_generated(self.root, True)
            unit.write_bytes(b"reviewed")
            unit.with_name("other.cpp").write_bytes(b"other")
            with self.assertRaises(ValueError):
                kernel.check_generated(self.root, True)

    def test_no_execution_without_a_distinct_complete_review(self):
        path = self.root / "upstream.sha256"
        self.enterContext(patch.object(artifacts, "LOCK", path))
        with self.assertRaisesRegex(ValueError, "missing reviewed"):
            artifacts.reviewed()
        rows = [f"{i:064x}  {name}\n" for i, name in enumerate(artifacts.FILES)]
        rows[0] = f"{build.CATALOG}  catalog.json\n"
        for invalid in (rows[:-1], rows * 2, rows[::-1]):
            path.write_text("".join(invalid))
            with self.assertRaises(ValueError):
                artifacts.reviewed()
        for digest in artifacts.RETIRED:
            path.write_text("".join(rows).replace(f"{2:064x}", digest))
            with self.assertRaisesRegex(ValueError, "retired"):
                artifacts.reviewed()
        path.write_text("".join(rows))
        reviewed = artifacts.reviewed()
        recipes = [evidence.recipe(platform, reviewed) for platform in build.TARGETS]
        self.assertEqual(recipes[0]["artifacts"], recipes[1]["artifacts"])
        self.assertNotEqual(recipes[0]["emsdk"], recipes[1]["emsdk"])

    def test_historical_variants_refused_before_build(self):
        for command in (
            ["engines/orca-adapter/build.sh", "--compact"],
            ["engines/orca-adapter/build.sh", "--sections", "amd64"],
            ["engines/orca-adapter/verify.sh", "--sdk-full", "arm64"],
            ["engines/orca-adapter/verify.sh", "--amd64", "--compare-native", str(self.root / "missing.tar")],
            ["tools/ci/orca_cli/run.sh", "APP", "--channel"],
            ["qualification/resources/run.sh", "--paths-build"],
            ["qualification/resources/run.sh", "--export"],
        ):
            with self.subTest(command=command):
                run = subprocess.run(["/bin/sh", *command], env={"PATH": ""}, capture_output=True)
                self.assertEqual(run.returncode, 2, run.stderr)

    def test_wrong_host_cannot_build_or_reuse_old_outputs(self):
        for args in (["--arm64"], ["--arm64-reference-build"]):
            run = subprocess.run(
                ["/bin/sh", build.HERE / "build.sh", *args], capture_output=True,
                env={"PATH": "", "RUNNER_OS": "Linux", "RUNNER_ARCH": "X64"},
            )
            self.assertEqual(run.returncode, 2, run.stderr)
            self.assertIn(b"Expected a native Linux/ARM64 runner", run.stderr)

    def test_replay_never_launches_stale_or_unreviewed_bytes(self):
        # Run the actual verifier with a synthetic build output. The browser
        # stand-in must not see a single invocation, even with a stale worker
        # left in target/ or a complete historical lock.
        source = self.root / build.HERE
        source.mkdir(parents=True)
        shutil.copy(build.HERE / "verify.sh", source)
        (source / "build.sh").write_text("exit 0\n")
        output = self.root / "target/orca-adapter"
        output.mkdir(parents=True)
        for name in artifacts.FILES:
            (output / name).write_text(name)
        for hook in ("tools/ci/build-sdk-consumer.sh", "docker"):
            script = self.root / hook
            script.parent.mkdir(parents=True, exist_ok=True)
            script.write_text("#!/bin/sh\ntouch called; exit 7\n")
            script.chmod(0o755)
        rows = [f"{hashlib.sha256(name.encode()).hexdigest()}  {name}\n" for name in artifacts.FILES]
        rows[0] = f"{build.CATALOG}  catalog.json\n"
        for state in ("missing", "retired", "stale"):
            if state == "retired":
                rows[2] = f"{next(iter(artifacts.RETIRED))}  plate.wasm\n"
            if state == "stale":
                rows[2] = f"{'a' * 64}  plate.wasm\n"
            if state != "missing":
                (self.root / artifacts.LOCK).write_text("".join(rows))
            run = subprocess.run(
                ["sh", source / "verify.sh", "--amd64"], cwd=self.root, capture_output=True,
                env={**os.environ, "PYTHONPATH": str(Path.cwd()), "PATH": f"{self.root}:{os.environ['PATH']}"},
            )
            self.assertNotEqual(run.returncode, 0)
            self.assertFalse((self.root / "called").exists())
            self.assertIn({"missing": b"missing reviewed", "retired": b"retired modified",
                           "stale": b"FAILED"}[state], run.stderr)
