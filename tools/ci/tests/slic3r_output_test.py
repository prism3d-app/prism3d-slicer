import subprocess
import tempfile
import unittest
from pathlib import Path


class Slic3rOutput(unittest.TestCase):
    def test_bounded_export(self) -> None:
        self.compile_and_run("bounded_output_test")

    def test_adapter_lifecycle(self) -> None:
        self.compile_and_run("conformance")

    def compile_and_run(self, name: str) -> None:
        root = Path(__file__).resolve().parents[3]
        with tempfile.TemporaryDirectory() as directory:
            binary = Path(directory) / name
            subprocess.run(
                [
                    "c++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-pedantic",
                    "-I", root, root / f"families/slic3r/tests/{name}.cpp",
                    "-o", binary,
                ],
                check=True,
            )
            subprocess.run([binary], check=True)
