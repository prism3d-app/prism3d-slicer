"""Exercise the local release selectors without downloads, Docker or an engine."""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RETIRED = {
    "bambu-studio": ("core", "observer", "compare"),
    "elegoo-slicer": ("factory", "walls", "paths"),
    "snapmaker-orca": (
        "factory", "pipeline", "project", "wasm", "walls", "walls-build",
        "fill", "fill-build", "scan", "scan-build", "draw", "draw-build",
        "singleton", "singleton-build",
    ),
}


class ReleaseSelectors(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.log = self.tmp / "calls"
        # No fallback to a host downloader, container runtime or interpreter.
        for name in ("basename", "cat", "cp", "diff", "dirname", "ls", "mkdir", "mktemp", "rm", "touch"):
            (self.tmp / name).symlink_to(shutil.which(name))
        self.tool("curl", 'test "$5" = -o; touch "$6"')
        self.tool("python3", """
            test "$1 $2 $3" = "-B -m qualification.snapmaker.prepare"
            mkdir "$4/in"
            touch "$4/release.sha256" "$4/moved.stl"
        """)
        self.tool("bun", """
            test "$*" = "engines/bambu-studio/consumer.ts release-id"
            exit "$RESULT"
        """)
        self.tool("docker", """
            case "$1" in
                build|buildx)
                    for stage do :; done
                    ls -1 "$stage" > "$TMPDIR/context"
                    while [ "$1" != --iidfile ]; do shift; done
                    echo release-id > "$2" ;;
                run)
                    if [ -f "$TMPDIR/no-receipt" ]; then exit 0; fi
                    for last do :; done
                    case "$last" in
                        ECC|ECC2) cat "$last.json" ;;
                        release-id) cat engines/snapmaker-orca/native.json ;;
                        *) exit 3 ;;
                    esac
                    exit "$RESULT" ;;
                image) test "$2" = rm ;;
                *) exit 4 ;;
            esac
        """)

    def tool(self, name, body):
        path = self.tmp / name
        path.write_text(f'#!/bin/sh\nset -eu\necho "{name} $*" >> "$TMPDIR/calls"\n{body}\n')
        path.chmod(0o755)

    def launch(self, engine, *args, result=0):
        self.log.write_text("")
        return subprocess.run(
            ["/bin/sh", f"engines/{engine}/run.sh", *args],
            cwd=ROOT, text=True, capture_output=True,
            env={"TMPDIR": str(self.tmp), "PATH": str(self.tmp), "RESULT": str(result)},
        )

    def test_reject_arguments_before_acquisition(self):
        for engine, modes in RETIRED.items():
            for args in [("",), ("--release",), ("--unknown",), ("", ""), *(("--" + m,) for m in modes)]:
                with self.subTest(engine=engine, args=args):
                    outcome = self.launch(engine, *args)
                    self.assertEqual(outcome.returncode, 2, outcome.stderr)
                    self.assertIn("release control only", outcome.stderr)
                    self.assertEqual(self.log.read_text(), "")

    def test_release_only_context_and_offline_repetitions(self):
        contexts = {
            "bambu-studio": "source.tgz b.AppImage binding.cpp presets.py release.py evidence.py",
            "elegoo-slicer": "source.tar.gz elegoo.AppImage fixtures.py capture.py release.sha256 profiles.sha256",
            "snapmaker-orca": "snap.tgz profiles.tgz vendor.AppImage release.sha256 in moved.stl capture.py diagnostics.py",
        }
        for engine, files in contexts.items():
            with self.subTest(engine=engine):
                outcome = self.launch(engine)
                self.assertEqual(outcome.returncode, 0, outcome.stderr)
                self.assertCountEqual((self.tmp / "context").read_text().splitlines(), files.split())
                calls = self.log.read_text().splitlines()
                build, = [c for c in calls if c.startswith("docker build")]
                self.assertIn("--platform linux/amd64", build)
                runs = [c for c in calls if c.startswith("docker run ")]
                if engine == "bambu-studio":
                    self.assertIn("--target reference", build)
                    self.assertIn("bun engines/bambu-studio/consumer.ts release-id", calls)
                    self.assertEqual(runs, [])
                else:
                    self.assertEqual(len(runs), 2)
                    for run in runs:
                        self.assertIn("--pull never --platform linux/amd64 --network none --read-only", run)
                        self.assertIn("release-id", run)
                    if engine == "elegoo-slicer":
                        self.assertTrue(runs[0].endswith("/capture.py ECC"))
                        self.assertTrue(runs[1].endswith("/capture.py ECC2"))
                    else:
                        self.assertEqual(runs[0], runs[1])
                        self.assertTrue(runs[0].endswith("release-id"))

    def test_matching_receipt_does_not_hide_a_failed_launch(self):
        for engine in RETIRED:
            with self.subTest(engine=engine):
                outcome = self.launch(engine, result=17)
                self.assertEqual(outcome.returncode, 1 if engine == "elegoo-slicer" else 17)
                self.assertNotIn("reproduced", outcome.stdout)

    def test_missing_receipt_is_not_a_successful_replay(self):
        (self.tmp / "no-receipt").touch()
        for engine in ("elegoo-slicer", "snapmaker-orca"):
            with self.subTest(engine=engine):
                outcome = self.launch(engine)
                self.assertEqual(outcome.returncode, 1, outcome.stderr)
                self.assertIn("docker run ", self.log.read_text())
                self.assertNotIn("reproduced", outcome.stdout)

    def test_only_reviewed_nested_build_or_launch_scripts(self):
        for engine in RETIRED:
            root = ROOT / "engines" / engine
            names = ("*.sh", "Dockerfile", "CMakeLists.txt", "*.cmake", "*browser.mjs", "worker.mjs")
            found = {str(path.relative_to(root)) for name in names for path in root.glob(f"*/**/{name}")}
            # The stock WASM replays are independent of the retired source modes.
            expected = (
                {"stock/run.sh", "stock/Dockerfile", "stock/compile-slice.sh", "stock/browser.mjs",
                 "stock/build-sdk-fixture.sh", "stock/sdk-browser.mjs"}
                if engine == "bambu-studio" else set()
            )
            self.assertEqual(found, expected)
        for path in (
            "bambu-studio/core/compare.py", "bambu-studio/core/control.py",
            "bambu-studio/core/transition.py", "bambu-studio/core/verify.py",
            "elegoo-slicer/factory/check.py", "elegoo-slicer/print/build.py",
            "elegoo-slicer/print/measure.py",
        ):
            with self.subTest(path=path):
                result = subprocess.run(
                    [sys.executable, "-B", ROOT / "engines" / path],
                    cwd=self.tmp, text=True, capture_output=True,
                    env={"PATH": str(self.tmp), "TMPDIR": str(self.tmp)},
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("retired", result.stderr)
