"""Test the archived hooks against synthetic types, never an observer ELF."""

import subprocess
import tempfile
import unittest
from pathlib import Path

CORE = Path(__file__).resolve().parents[3] / "engines/bambu-studio/core"


class Hooks(unittest.TestCase):
    def test_only_fixed_seeds_and_bounded_waypoints(self):
        # Compile just the standalone helpers against synthetic types.
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "hooks"
            subprocess.run(
                [
                    "c++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-pedantic",
                    "-I", CORE, "-x", "c++", "-", "-o", binary,
                ],
                input=b"""
#include "observer.hpp"
#include <cassert>
#include <vector>
struct Point { double x() const { return 12; } double y() const { return 34; } };
int main() {
    setenv("BAMBU_ROUTE_CONTROL", "writer", 1);
    assert(h3c::seed(2, 17.5f) == 17.5f);
    setenv("BAMBU_ROUTE_CONTROL", "zero", 1);
    assert(h3c::seed(2, 17.5f) == 0.f);
    setenv("BAMBU_ROUTE_CONTROL", "centers", 1);
    for (unsigned q = 2; q <= 6; ++q)
        assert(h3c::seed(q, 17.5f) == (q % 2 ? 146.f : 128.f));
    try { h3c::seed(7, 0.f); return 1; } catch (const std::runtime_error&) {}
    setenv("BAMBU_ROUTE_CONTROL", "123", 1);
    try { h3c::seed(2, 0.f); return 1; } catch (const std::runtime_error&) {}
    unsetenv("BAMBU_ROUTE_CONTROL");
    try { h3c::seed(2, 0.f); return 1; } catch (const std::runtime_error&) {}
    try { h3c::route(2, std::vector<Point>(6), Point{}); return 1; }
    catch (const std::runtime_error&) {}
    h3c::position(2, 17.5f, 128, 128, 265);
    h3c::route(2, std::vector<Point>(2), Point{});
    h3c::Cooling{0, 1, 4, 9, 7, 5, 1, 6, 59.75f, 63, 60, 58.75f, .8f, 220, 0, 173, 210}.report();
}
""",
                check=True,
            )
            result = subprocess.run([binary], capture_output=True, check=True)
        self.assertEqual(result.stdout, b"")
        self.assertIn(b"Q2 writerX=17.5 seedX=128 parsed=128,265", result.stderr)
        self.assertIn(b"Q2 origin=12,34 12,34 12,34", result.stderr)
        self.assertIn(b"nominalId=9 heatId=7 lower=5,1 selected=6,59.75", result.stderr)
        self.assertIn(b"duration=58.75", result.stderr)
