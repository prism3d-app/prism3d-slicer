import configparser
import subprocess
import tempfile
import unittest
from pathlib import Path

from engines.prusaslicer.profiles import catalog, resolve


class PrusaSelection(unittest.TestCase):
    def test_refuse_source_drift_before_unpacking(self) -> None:
        with self.assertRaisesRegex(ValueError, "source drift"):
            catalog(Path(__file__))

    def test_later_parents_then_child_win_within_kind(self) -> None:
        config = configparser.ConfigParser()
        config.read_dict(
            {
                "filament:base": {"a": "wrong group"},
                "print:base": {"a": "base", "b": "base"},
                "print:other": {"a": "other", "b": "other"},
                "print:leaf": {"inherits": "base; other", "b": "leaf"},
            }
        )
        chain, result = resolve(config, "print:leaf")
        self.assertEqual(
            [name for name, _ in chain], ["print:base", "print:other", "print:leaf"]
        )
        self.assertEqual((result["a"], result["b"]), ("other", "leaf"))
        for parent in ("missing", "leaf"):
            config["print:base"]["inherits"] = parent
            with self.assertRaisesRegex(ValueError, "invalid parent"):
                resolve(config, "print:leaf")

    def test_stock_combinations_without_upstream(self) -> None:
        self.compile_and_run("selection_test.cpp")

    def test_typed_config_record_without_upstream(self) -> None:
        self.compile_and_run("config/record_test.cpp")

    def test_config_reader_without_upstream(self) -> None:
        self.compile_and_run("config/reader_test.cpp")

    def test_stock_plan_selection_and_placement_without_upstream(self) -> None:
        self.compile_and_run("stock/fixture_test.cpp")

    def test_serial_scheduler_without_upstream(self) -> None:
        self.compile_and_run("wasm/serial_test.cpp")

    def test_surface_trace_without_upstream(self) -> None:
        self.compile_and_run("wasm/surface_test.cpp")

    def test_pattern_trace_without_upstream(self) -> None:
        self.compile_and_run("wasm/pattern_test.cpp")

    def test_singleton_index_and_generator_state(self) -> None:
        self.compile_and_run("wasm/singleton_test.cpp")

    def compile_and_run(self, source: str) -> None:
        root = Path(__file__).resolve().parents[3]
        with tempfile.TemporaryDirectory() as directory:
            binary = Path(directory) / "test"
            subprocess.run(
                [
                    "c++",
                    "-std=c++17",
                    "-Wall",
                    "-Wextra",
                    "-Werror",
                    "-pedantic",
                    "-I",
                    root,
                    "-I",
                    root / "engines/prusaslicer",
                    root / "engines/prusaslicer" / source,
                    "-o",
                    binary,
                ],
                check=True,
            )
            subprocess.run([binary], check=True, timeout=10)
