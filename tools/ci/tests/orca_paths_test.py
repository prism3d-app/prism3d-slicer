import hashlib
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RESOURCES = Path("qualification/resources")


class ArachnePaths(unittest.TestCase):
    def test_borrowed_junctions(self):
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "junctions"
            subprocess.run(
                [
                    "c++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-pedantic",
                    ROOT / RESOURCES / "paths/junction_view_test.cpp", "-o", binary,
                ],
                check=True,
            )
            subprocess.run([binary], check=True)

    def test_build_only_does_not_run_or_pin(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            resources = root / RESOURCES
            shutil.copytree(ROOT / RESOURCES, resources)
            lock = resources / "paths/paths.sha256"
            lock.unlink(missing_ok=True)
            (root / "engines/orca").mkdir(parents=True)
            recipe = Path("engines/orca/Dockerfile")
            shutil.copyfile(ROOT / recipe, root / recipe)
            self.stub_replay(root, build_only=True)
            env = {**os.environ, "PATH": f"{tmp}:{os.environ['PATH']}"}
            run = ["sh", resources / "run.sh"]
            refused = subprocess.run(
                [*run, "--paths"], cwd=root, env=env, capture_output=True
            )
            self.assertNotEqual(refused.returncode, 0)
            self.assertIn(b"Missing reviewed paths.sha256", refused.stderr)
            self.assertFalse((root / "calls").exists())
            built = subprocess.check_output(
                [*run, "--paths-build"], cwd=root, env=env, text=True
            )
            self.assertEqual(built, self.digests("paths"))
            info, build = (root / "calls").read_text().splitlines()
            self.assertTrue(info.startswith("info "))
            self.assertIn("--target paths ", build)
            self.assertIn("junctions=qualification/resources/paths ", build)
            self.assertFalse(lock.exists())
            stock = (ROOT / recipe).read_bytes()
            self.assertEqual((root / recipe).read_bytes(), stock)
            core = b"cmake --build build --target libslic3r -j8"
            expected = stock.replace(core, core[:-1] + b"2")
            self.assertNotEqual(stock, expected)
            self.assertTrue((root / "assembled").read_bytes().startswith(expected))
            for changed in (stock + stock, expected):
                (root / recipe).write_bytes(changed)
                failed = subprocess.run(
                    [*run, "--paths-build"], cwd=root, env=env, capture_output=True
                )
                self.assertNotEqual(failed.returncode, 0)
                self.assertEqual(failed.stdout, b"")

    def test_replay_checks_both_files_before_running_either_worker(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            resources = root / RESOURCES
            shutil.copytree(ROOT / RESOURCES, resources)
            recipe = Path("engines/orca/Dockerfile")
            (root / recipe.parent).mkdir(parents=True)
            shutil.copyfile(ROOT / recipe, root / recipe)
            self.stub_replay(root)
            env = {**os.environ, "PATH": f"{tmp}:{os.environ['PATH']}"}
            lock = resources / "paths/paths.sha256"
            history = self.digests("history")
            candidate = self.digests("paths")
            (resources / "history/history.sha256").write_text(history)
            for contents, worker in (
                (history, "history"),  # Even a matching lock can't reuse the control.
                (history, "paths"),
                (candidate.splitlines()[0] + "\n", "paths"),
                (candidate.replace(hashlib.sha256(b"glue").hexdigest(), "0" * 64), "paths"),
                (candidate + candidate, "paths"),
            ):
                lock.write_text(contents)
                result = subprocess.run(
                    ["sh", resources / "run.sh", "--paths"], cwd=root,
                    env={**env, "CANDIDATE": worker}, capture_output=True,
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse((root / "executed").exists())
            lock.write_text(candidate)
            for failure in ("history", "paths", "none"):
                result = subprocess.run(
                    ["sh", resources / "run.sh", "--paths"], cwd=root,
                    env={**env, "FAIL_ARM": failure}, capture_output=True,
                )
                self.assertEqual(result.returncode == 0, failure == "none", result.stderr)
                self.assertEqual((root / "executed").read_text(), "history\npaths\n")
                self.assertEqual((root / "compared").exists(), failure == "none")
                (root / "executed").unlink()

    @staticmethod
    def digests(target):
        return (
            f"{hashlib.sha256(b'glue').hexdigest()}  browser.mjs\n"
            f"{hashlib.sha256(target.encode()).hexdigest()}  browser.wasm\n"
        )

    @staticmethod
    def stub_replay(root, build_only=False):
        def stub(name, script):
            path = root / name
            path.write_text("#!/bin/sh\nset -eu\n" + script)
            path.chmod(0o755)

        for name in ("curl", "tar", "python3"):
            stub(name, "exit 19\n" if build_only else "exit 0\n")
        stub("node", "exit 19\n" if build_only else """
case "$1" in
    */compare.mjs)
        test "$(cat "$2")" = history
        test "$(cat "$3")" = paths
        touch compared
        ;;
    */fixtures.mjs) ;;
    *) exit 19 ;;
esac
""")
        # Skip only the driver tarball. Use real SHA-256 checks for both workers.
        sha = shutil.which("shasum")
        stub("shasum", f'[ "$2" != 512 ] || exit 0\nexec "{sha}" "$@"\n')
        stub("docker", """
echo "$*" >> calls
case "$1" in
    info) echo arm64 ;;
    buildx)
        for arg in "$@"; do
            case "$arg" in
                type=local,dest=*) dest=${arg#type=local,dest=} ;;
                */Dockerfile) cp "$arg" assembled ;;
            esac
        done
        mkdir "$dest"
        printf glue > "$dest/browser.mjs"
        worker=${dest##*/}
        if [ "$worker" = paths ]; then worker=${CANDIDATE:-paths}; fi
        printf '%s' "$worker" > "$dest/browser.wasm"
        ;;
    run)
        while [ "$1" != replay.mjs ]; do shift; done
        echo "$2" >> executed
        echo "$2"
        test "$2" != "$FAIL_ARM"
        ;;
    *) exit 19 ;;
esac
""")
