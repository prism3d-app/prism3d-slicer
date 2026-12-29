import subprocess
import tempfile
import unittest
from pathlib import Path


class Slic3rOutput(unittest.TestCase):
    def test_bounded_export(self) -> None:
        root = Path(__file__).resolve().parents[3]
        with tempfile.TemporaryDirectory() as directory:
            binary = Path(directory) / "bounded_output_test"
            subprocess.run(
                [
                    "c++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-pedantic",
                    "-I", root, root / "families/slic3r/tests/bounded_output_test.cpp",
                    "-o", binary,
                ],
                check=True,
            )
            subprocess.run([binary], check=True)
