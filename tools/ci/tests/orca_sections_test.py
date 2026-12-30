import hashlib
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
ADAPTER = Path("engines/orca-adapter")


class SectionReuse(unittest.TestCase):
    def test_exact_match_regeneration_eviction_and_unwind(self):
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "sections"
            subprocess.run(
                [
                    "c++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-pedantic",
                    ROOT / ADAPTER / "sections/cache_test.cpp", "-o", binary,
                ],
                check=True,
            )
            subprocess.run([binary], check=True)

    def test_build_checks_extent_and_never_launches_a_worker(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.stage(root)
            env = {**os.environ, "PATH": f"{tmp}:{os.environ['PATH']}", "CHANGE": ""}
            command = ["sh", ADAPTER / "build.sh", "--sections"]
            for change in ("bad-control", "same-wasm", "bad-catalog"):
                result = subprocess.run(
                    command, cwd=root, env={**env, "CHANGE": change}, capture_output=True
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, b"")
            proposed = subprocess.check_output(
                command, cwd=root, env=env, text=True, stderr=subprocess.PIPE
            )
            self.assertEqual(proposed, self.digests("sections", "sections"))
            self.assertFalse((root / ADAPTER / "sections.sha256").exists())
            self.assertFalse((root / "launched").exists())

    @staticmethod
    def digests(wasm, worker):
        values = {
            "catalog.json": "catalog",
            "plate.mjs": "glue",
            "plate.wasm": wasm,
            "test.worker.js": worker,
        }
        return "".join(
            f"{hashlib.sha256(data.encode()).hexdigest()}  {name}\n"
            for name, data in values.items()
        )

    def stage(self, root):
        shutil.copytree(ROOT / ADAPTER, root / ADAPTER)
        for name in ("artifacts", "compact", "extent"):
            data = self.digests("old" if name == "artifacts" else "compact", name)
            (root / ADAPTER / f"{name}.sha256").write_text(data)
        (root / "qualification").symlink_to(ROOT / "qualification")
        for fragment in (
            "engines/orca/Dockerfile",
            "tools/ci/*/Dockerfile.append",
            "tools/ci/orca_cli/*/Dockerfile.append",
        ):
            for source in ROOT.glob(fragment):
                dest = root / source.relative_to(ROOT)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, dest)
        self.stub_tools(root)

    @staticmethod
    def stub_tools(root):
        def stub(name, code):
            tool = root / name
            tool.write_text("#!/bin/sh\nset -eu\n" + code)
            tool.chmod(0o755)

        stub("bunx", 'test "$1" = tsc\n')
        stub("bun", """
test "$1" = build
out=${3%/*}
name=${out#target/orca-}
if [ "$name" = extent ] && [ "${CHANGE-}" = bad-control ]; then name=other; fi
if [ "$name" = sections ]; then grep -Fq 'from "./sections";' "$3"; fi
printf '%s' "$name" > "$out/test.worker.js"
""")
        stub("docker", """
case "$1" in
    info) echo arm64; exit ;;
    buildx) test "$2" = build ;;
    *) touch launched; exit 18 ;;
esac
for arg in "$@"; do
    case "$arg" in
        type=local,dest=*) out=${arg#type=local,dest=} ;;
        */Dockerfile) recipe=$arg ;;
    esac
done
mkdir -p "$out"
name=${out#target/orca-}
printf catalog > "$out/catalog.json"
printf glue > "$out/plate.mjs"
if [ "$name" = sections ]; then
    grep -Fq 'FROM compact-plate AS sections-plate' "$recipe"
    case "${CHANGE-}" in
        bad-catalog) printf drift > "$out/catalog.json" ;;
        same-wasm) name=compact ;;
    esac
fi
printf '%s' "$name" > "$out/plate.wasm"
""")
