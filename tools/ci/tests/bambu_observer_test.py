"""Test the isolated proposal boundary, never execute an observer ELF."""

import hashlib
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

CORE = Path(__file__).resolve().parents[3] / "engines/bambu-studio/core"


class Proposal(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        # Stub the ARM64 loader and tools, not the ordering or exit policy.
        self.script = (CORE / "build.sh").read_text().replace(
            "/lib/ld-linux-aarch64.so.1", "loader-stub"
        )
        self.tool("loader-stub", "echo /lib/ld-linux-aarch64.so.1")
        self.tool(
            "nm",
            """for entry in PerimeterGenerator::process_classic Print::apply Print::validate \\
                Print::process Print::export_gcode store_bbs_3mf; do
                echo " T Slic3r::$entry("
            done""",
        )
        self.tool(
            "sha256sum",
            """case "$1" in
                -c) cat >> checks ;;
                build/observer) /usr/bin/sha256sum "$1" ;;
                *) echo libraries ;;
            esac""",
        )
        self.tool(
            "cmake",
            """echo "$*" >> commands
            if [ "$1" = --build ]; then
                mkdir -p build
                if [ "$5" = observer ]; then
                    printf '#!/bin/sh\\ntouch ran\\n' > build/observer
                    chmod +x build/observer
                    exit "$BUILD_EXIT"
                fi
            fi""",
        )
        self.tool(
            "python3",
            """echo "$*" >> commands
            if [ "$2" = /core/verify.py ]; then
                echo settings
                exit "$VERIFY_EXIT"
            fi""",
        )

    def tool(self, name, body):
        path = self.root / name
        path.write_text("#!/bin/sh\nset -e\n" + body + "\n")
        path.chmod(0o755)

    def build(self, mode, verify=0, build=0):
        return subprocess.run(
            ["sh", "-s", "--", mode],
            cwd=self.root,
            input=self.script,
            text=True,
            capture_output=True,
            env={
                **os.environ,
                "PATH": f"{self.root}:{os.environ['PATH']}",
                "VERIFY_EXIT": str(verify),
                "BUILD_EXIT": str(build),
            },
        )

    def test_core_proposes_after_verified_series_without_running_or_returning_it(self):
        result = self.build("--core")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "settings\n")
        self.assertEqual(
            (self.root / "commands").read_text().splitlines(),
            [
                "-GNinja -S /core -B build",
                "--build build -j1",
                "-I /core/transition.py",
                "-B /core/verify.py",
                "-S /core -B build -DBAMBU_OBSERVER=ON",
                "--build build -j1 --target observer",
            ],
        )
        before, _, after = (self.root / "checks").read_text().splitlines()
        self.assertEqual(before, after)
        self.assertTrue(before.endswith("  build/factory"))
        digest = hashlib.sha256((self.root / "build/observer").read_bytes()).hexdigest()
        self.assertIn(f"{digest}  build/observer", result.stderr)
        self.assertFalse((self.root / "ran").exists())

    def test_compare_never_requests_a_proposal(self):
        result = self.build("--compare")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "settings\n")
        self.assertNotIn("observer", (self.root / "commands").read_text())

    def test_only_replay_reaches_the_locked_driver_after_build(self):
        result = self.build("--observer")
        self.assertEqual(result.returncode, 0, result.stderr)
        commands = (self.root / "commands").read_text().splitlines()
        self.assertEqual(commands[3], "-B /core/verify.py")
        self.assertEqual(commands[-2], "--build build -j1 --target observer")
        self.assertEqual(commands[-1], "-B /core/control.py")
        self.assertNotIn("Proposed", result.stderr)

    def test_failed_check_stops_before_observer_configuration(self):
        result = self.build("--core", verify=17)
        self.assertEqual(result.returncode, 17)
        self.assertNotIn("OBSERVER", (self.root / "commands").read_text())

    def test_failed_link_cannot_propose_leftover_bytes(self):
        result = self.build("--core", build=13)
        self.assertEqual(result.returncode, 13)
        self.assertNotIn("build/observer", result.stderr)
        self.assertFalse((self.root / "ran").exists())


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
