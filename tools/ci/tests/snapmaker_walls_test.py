"""Exercise the staged wall replay launcher without upstream downloads or Docker."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


class WallLauncher(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.engine = self.root / "engines/snapmaker-orca"
        shutil.copytree("engines/snapmaker-orca", self.engine)
        self.lock = self.engine / "walls/walls.sha256"
        self.fill = self.engine / "fill/fill.sha256"
        self.scan = self.engine / "scan/scan.sha256"
        self.inputs = self.root / "inputs"
        self.inputs.mkdir()

    def launch(self, mode):
        return subprocess.run(
            ["sh", self.engine / "run.sh", mode],
            env=os.environ | {
                "PATH": f"{self.root}:{os.environ['PATH']}",
                "SNAPMAKER_INPUTS": str(self.inputs),
            },
            capture_output=True, text=True, check=False,
        )

    def test_checked_in_pairs_reach_acquisition(self):
        for mode in ("--walls", "--fill", "--scan", "--draw", "--singleton"):
            with self.subTest(mode=mode):
                result = self.launch(mode)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("snap.tgz", result.stderr)

    def test_singleton_requires_its_own_identity_and_prior_locks(self):
        candidate = self.engine / "singleton/singleton.sha256"
        draw = self.engine / "draw/draw.sha256"
        draw.unlink()
        self.assertIn("draw digests required", self.launch("--singleton").stderr)
        shutil.copy("engines/snapmaker-orca/draw/draw.sha256", draw)
        pin = candidate.read_bytes()
        candidate.unlink()
        for lock in (None, b"", pin + pin, self.scan.read_bytes(), draw.read_bytes()):
            with self.subTest(lock=lock):
                if lock is not None:
                    candidate.write_bytes(lock)
                result = self.launch("--singleton")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("singleton digests required", result.stderr)
        self.assertIn("snap.tgz", self.launch("--scan").stderr)
        self.assertIn("snap.tgz", self.launch("--draw").stderr)

    def test_draw_requires_the_scan_and_draw_locks(self):
        draw = self.engine / "draw/draw.sha256"
        observer, module = draw.read_bytes().splitlines(keepends=True)
        self.scan.unlink()
        self.assertIn("scan digests required", self.launch("--draw").stderr)
        shutil.copy("engines/snapmaker-orca/scan/scan.sha256", self.scan)
        draw.unlink()
        for lock in (None, observer, module, module + observer, self.scan.read_bytes()):
            with self.subTest(lock=lock):
                if lock is not None:
                    draw.write_bytes(lock)
                result = self.launch("--draw")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("draw digests required", result.stderr)
        self.assertIn("snap.tgz", self.launch("--scan").stderr)

    def test_scan_requires_the_full_chain_and_never_substitutes_the_fill_lock(self):
        observer, module = self.scan.read_bytes().splitlines(keepends=True)
        self.fill.unlink()
        self.assertIn("fill digests required", self.launch("--scan").stderr)
        shutil.copy("engines/snapmaker-orca/fill/fill.sha256", self.fill)
        self.scan.unlink()
        for lock in (None, observer, module, module + observer, self.fill.read_bytes()):
            with self.subTest(lock=lock):
                if lock is not None:
                    self.scan.write_bytes(lock)
                result = self.launch("--scan")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("scan digests required", result.stderr)
        self.assertIn("snap.tgz", self.launch("--fill").stderr)

    def test_fill_requires_its_own_complete_lock_and_the_wall_lock(self):
        observer, wasm = self.fill.read_bytes().splitlines(keepends=True)
        self.lock.unlink()
        self.assertIn("wall digests required", self.launch("--fill").stderr)
        shutil.copy("engines/snapmaker-orca/walls/walls.sha256", self.lock)
        self.fill.unlink()
        for lock in (None, observer, wasm, wasm + observer, self.lock.read_bytes()):
            with self.subTest(lock=lock):
                if lock is not None:
                    self.fill.write_bytes(lock)
                result = self.launch("--fill")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("fill digests required", result.stderr)
        self.assertIn("snap.tgz", self.launch("--walls").stderr)

    def test_incomplete_lock_fails_before_acquisition(self):
        self.lock.unlink()
        observer = "a" * 64 + "  observer\n"
        wasm = "b" * 64 + "  walls.wasm\n"
        for lock in (None, "", observer, wasm, wasm + observer, observer + wasm + wasm):
            with self.subTest(lock=lock):
                if lock is not None:
                    self.lock.write_text(lock)
                result = self.launch("--walls")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("reviewed Snapmaker wall digests required", result.stderr)

    def test_singleton_sampler_preserves_the_following_draw(self):
        binary = self.root / "sampler"
        subprocess.run(
            ["c++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-pedantic",
             self.engine / "singleton/region_index_test.cpp", "-o", binary],
            check=True,
        )
        subprocess.run([binary], check=True)

    def test_build_only_stops_before_vendor_acquisition_and_execution(self):
        # The fake stage has no vendor AppImage or proposed digest file.
        for archive in ("snap.tgz", "profiles.tgz"):
            (self.inputs / archive).touch()
        shutil.copytree("qualification/snapmaker", self.root / "qualification/snapmaker")
        for name, script in {
            "python3": 'test "$3" = qualification.snapmaker.prepare',
            "docker": 'echo "$1 $2 $3 $4 $5 $6"',
        }.items():
            tool = self.root / name
            tool.write_text("#!/bin/sh\n" + script + "\n")
            tool.chmod(0o755)
        for stage in ("singleton", "draw", "scan", "fill", "walls"):
            with self.subTest(stage=stage):
                lock = self.engine / stage / f"{stage}.sha256"
                lock.unlink()
                target = "wall_digests" if stage == "walls" else f"{stage}_digests"
                result = self.launch(f"--{stage}-build")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, f"build --progress=plain --target {target} --platform linux/arm64\n")
                self.assertFalse(lock.exists())
