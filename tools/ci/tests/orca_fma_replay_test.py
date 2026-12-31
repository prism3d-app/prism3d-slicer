"""No execution without reviewed binaries and FMA on the actual Linux host."""

import io
import json
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

cpu = import_module("engines.orca-adapter.fma_cpu")
probe = import_module("engines.orca-adapter.fma_replay")


class FmaReplay(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_require_both_linux_flags_on_every_processor(self):
        first = "processor\t: 0\nflags\t: sse avx fma avx2\n"
        second = "processor : 1\nflags : fma avx sse\n"
        cpu.require_features(first + "\n" + second)
        for text in ("", "flags : fma avx", "processor : 1", second.replace("avx", "avx2"),
                     first.replace("fma", "fma4"), first + "\n" + second.replace("fma", ""),
                     first + "\nprocessor : 1"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                cpu.require_features(text)

    def test_no_subset_and_all_guards_precede_first_launch(self):
        for name, body in (
            ("uname", "echo Linux x86_64"),
            ("docker", """
if [ "$1" = info ]; then echo linux/amd64; exit; fi
test "$2" = build
echo "$*" > "$LOG/build"
for arg in "$@"; do
    case "$arg" in recipe=*) cp "${arg#recipe=}/Dockerfile" "$LOG/recipe" ;; esac
done
exit 17
"""),
        ):
            path = self.root / name
            path.write_text("#!/bin/sh\nset -eu\n" + body)
            path.chmod(0o755)
        command = ["sh", "engines/orca-adapter/fma-replay.sh"]
        env = {**os.environ, "PATH": f"{self.root}:{os.environ['PATH']}", "LOG": str(self.root),
               "RUNNER_ARCH": "X64", "RUNNER_OS": "Linux"}
        for args, arch in ((["both"], "X64"), ([], "ARM64")):
            run = subprocess.run([*command, *args], env={**env, "RUNNER_ARCH": arch}, capture_output=True)
            self.assertEqual(run.returncode, 2)
        self.assertFalse((self.root / "build").exists())
        run = subprocess.run(command, env=env, capture_output=True)
        self.assertEqual(run.returncode, 17, run.stderr)
        self.assertIn("--target fma-results --no-cache-filter fma-run", (self.root / "build").read_text())
        recipe = (self.root / "recipe").read_text()
        guards, launches = recipe.split("FROM fma-build AS fma-run")[1].split("timeout -k 5 60")
        for required in ("USER 10001", "sha256sum -c fma.sha256", "cmp /reviewed.sha256 fma.sha256",
                         probe.capacity.NINE, probe.OBJECTS, "ulimit -f 163840", "--network=none",
                         "python3 -B fma_cpu.py"):
            self.assertIn(required, guards)
        self.assertIn("timeout -k 5 480", launches)
        self.assertNotIn("native-build/reference ", launches)

    def test_untested_or_changed_driver_cannot_replace_original(self):
        pins = probe.reviewed()
        self.assertEqual(pins["fma/base"], probe.reference.reviewed("amd64"))
        rows = probe.LOCK.read_text().splitlines(keepends=True)
        lock = self.root / "lock"
        for bad in (rows[1:], rows[::-1], rows + rows[:1], [rows[0].replace(pins["fma/base"], "1" * 64), *rows[1:]]):
            lock.write_text("".join(bad))
            with patch.object(probe, "LOCK", lock), self.assertRaises(ValueError):
                probe.reviewed()

    def test_predictions_cannot_authorize_an_export_or_hide_a_new_mismatch(self):
        (self.root / "fma.sha256").write_bytes(probe.LOCK.read_bytes())
        controls = probe.reference.controls()

        def measure(root, name, meshes, settings):
            mode = root.name
            if mode == "both" or (mode == "width" and name == "pair"):
                output = controls[name][2:]
            elif mode in ("width", "flow") and name == "nine":
                output = probe.results.MIXED["10" if mode == "width" else "01"]
            else:
                output = probe.results.AMD64[name]
            return (*output, [])

        with patch.object(probe.replay, "measure", side_effect=measure), \
                redirect_stderr(io.StringIO()) as log, redirect_stdout(io.StringIO()) as out:
            with self.assertRaisesRegex(ValueError, "base/pair.*width/nine.*flow/pair.*avx/nine"):
                probe.report(self.root)
        self.assertEqual(out.getvalue(), "")
        rows = [json.loads(line.removeprefix("fma ")) for line in log.getvalue().splitlines()]
        self.assertEqual(len(rows), 10)
        self.assertEqual(sum(row["matchesControl"] for row in rows), 3)
        self.assertTrue(all(row["matchesPrediction"] for row in rows))
        with patch.object(probe.replay, "measure", return_value=(1, "a" * 64, [])):
            with self.assertRaisesRegex(ValueError, "baseline"):
                probe.report(self.root)
