import hashlib
import os
import subprocess
import tempfile
import unittest
from pathlib import Path


class StockTransfer(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.plans = self.root / "tmp"
        self.plans.mkdir()
        for name in ("runtime", "config-reference", "stock-reference"):
            (self.root / name).write_bytes(name.encode())
        self.pin("runtime", "build.sha256")
        self.pin("build.sha256", "candidate.sha256")
        self.pin("config-reference", "config-reference.sha256")
        self.pin("stock-reference", "stock-reference.sha256")
        # Never execute the real planner. Simulate a private diagnostic
        # message as well as the expected output files in a fresh tmpfs.
        wrapper = self.root / "timeout"
        wrapper.write_text(
            '#!/bin/sh\n'
            'test "$*" = "-k 5 60 /stock-reference" || exit 1\n'
            'touch attempted\necho PRIVATE\necho PRIVATE >&2\n'
        )
        wrapper.chmod(0o700)
        for i in range(10):
            self.file(i).write_bytes(bytes([i]) * (256 * i + 1))

    def file(self, index):
        return self.plans / f"stock-{index}.plan"

    def pin(self, name, lock):
        digest = hashlib.sha256((self.root / name).read_bytes()).hexdigest()
        (self.root / lock).write_text(f"{digest}  {name}\n")

    def attempt(self):
        script = Path(__file__).resolve().parents[3] / "engines/prusaslicer/stock/run.sh"
        result = subprocess.run(
            ["sh", script], cwd=self.root, capture_output=True, timeout=5,
            env={"PATH": f"{self.root}:{os.environ['PATH']}"},
        )
        self.assertNotIn(b"PRIVATE", result.stdout + result.stderr)
        return result

    def test_exact_counted_frames_in_request_order(self):
        self.file(9).write_bytes(bytes(128 * 1024))
        result = self.attempt()
        self.assertEqual(result.returncode, 0)
        expected = bytearray()
        for i in range(10):
            data = self.file(i).read_bytes()
            expected += len(data).to_bytes(4, "little") + data
        self.assertEqual(result.stdout, expected)

    def test_reject_extra_mini_missing_empty_and_oversized_plans(self):
        self.file(10).write_bytes(b"outside")
        self.assertNotEqual(self.attempt().returncode, 0)
        self.file(0).unlink()
        self.assertNotEqual(self.attempt().returncode, 0)
        self.file(10).unlink()
        for size in (0, 128 * 1024 + 1):
            self.file(0).write_bytes(bytes(size))
            self.assertNotEqual(self.attempt().returncode, 0)

    def test_check_actual_planner_and_runtime_before_execution(self):
        for name in ("stock-reference", "runtime", "config-reference"):
            path = self.root / name
            path.write_bytes(b"drift")
            self.assertNotEqual(self.attempt().returncode, 0)
            path.write_bytes(name.encode())
        self.pin("config-reference", "stock-reference.sha256")
        self.assertNotEqual(self.attempt().returncode, 0)
        self.assertFalse((self.root / "attempted").exists())
