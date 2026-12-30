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
            for name in ("curl", "node"):
                (root / name).write_text("#!/bin/sh\nexit 19\n")
                (root / name).chmod(0o755)
            docker = root / "docker"
            docker.write_text("""#!/bin/sh
set -eu
echo "$*" >> calls
if [ "$1" = info ]; then echo arm64; exit; fi
case "$*" in
    "buildx build "*"--target paths "*"junctions=qualification/resources/paths "*) ;;
    *) exit 17 ;;
esac
for arg in "$@"; do
    case "$arg" in
        type=local,dest=*) dest=${arg#type=local,dest=} ;;
        */Dockerfile) cp "$arg" assembled ;;
    esac
done
mkdir "$dest"
printf glue > "$dest/browser.mjs"
printf wasm > "$dest/browser.wasm"
""")
            docker.chmod(0o755)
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
            self.assertEqual(
                built,
                f"{hashlib.sha256(b'glue').hexdigest()}  browser.mjs\n"
                f"{hashlib.sha256(b'wasm').hexdigest()}  browser.wasm\n",
            )
            self.assertEqual(len((root / "calls").read_text().splitlines()), 2)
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
