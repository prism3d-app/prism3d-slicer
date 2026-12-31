"""Keep the synthetic sampler check independent of any slicer build."""

import subprocess
import tempfile
import unittest
from pathlib import Path


class Sampler(unittest.TestCase):
    def test_singleton_sampler_preserves_the_following_draw(self):
        engine = Path(__file__).resolve().parents[3] / "engines/snapmaker-orca"
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "sampler"
            subprocess.run(
                ["c++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-pedantic",
                 engine / "singleton/region_index_test.cpp", "-o", binary],
                check=True,
            )
            subprocess.run([binary], check=True)
