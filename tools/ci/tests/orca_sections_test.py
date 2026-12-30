import hashlib
import os
import shutil
import subprocess
import tempfile
import unittest
from copy import deepcopy
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
ADAPTER = Path("engines/orca-adapter")
artifacts = import_module("engines.orca-adapter.artifacts")
capacity = import_module("engines.orca-adapter.capacity")
evidence = import_module("engines.orca-adapter.evidence")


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
            self.assertEqual(proposed, self.digests("sections", "sections", "loader"))
            self.assertFalse((root / ADAPTER / "sections.sha256").exists())
            self.assertFalse((root / "launched").exists())

    def test_replay_requires_locked_artifacts_before_browser(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.stage(root)
            env = {**os.environ, "PATH": f"{tmp}:{os.environ['PATH']}"}
            command = ["sh", ADAPTER / "verify.sh", "--sections", "--capacity", "APP"]
            missing = subprocess.run(command, cwd=root, env=env, capture_output=True)
            self.assertNotEqual(missing.returncode, 0)
            self.assertIn(b"missing reviewed adapter lock", missing.stderr)
            self.assertFalse((root / "target").exists())
            pins = self.digests("sections", "sections", "loader")
            (root / ADAPTER / "sections.sha256").write_text(pins)
            for change in ("loader", "wasm", "worker"):
                failed = subprocess.run(
                    command, cwd=root, env={**env, "CHANGE": change}, capture_output=True
                )
                self.assertNotEqual(failed.returncode, 0)
                self.assertIn(b"FAILED", failed.stderr)
                self.assertFalse((root / "launched").exists())
            # The fake browser refuses execution. The valid lock must reach it
            # and propagate that failure instead of falling back to a control.
            failed = subprocess.run(command, cwd=root, env=env, capture_output=True)
            self.assertEqual(failed.returncode, 18, failed.stderr)
            self.assertTrue((root / "launched").exists())
            self.assertEqual((root / "launched").read_text(), "packed-client")

    @staticmethod
    def digests(wasm, worker, glue="glue"):
        values = {
            "catalog.json": "catalog",
            "plate.mjs": glue,
            "plate.wasm": wasm,
            "test.worker.js": worker,
        }
        return "".join(
            f"{hashlib.sha256(data.encode()).hexdigest()}  {name}\n"
            for name, data in values.items()
        )

    def stage(self, root):
        shutil.copytree(ROOT / ADAPTER, root / ADAPTER)
        (root / ADAPTER / "sections.sha256").unlink()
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
        (root / "tools/ci/build-sdk-consumer.sh").write_text(
            "set -eu\nmkdir -p target/sdk-browser/orca\n"
            "printf packed-client > target/sdk-browser/orca/consumer.js\n"
        )
        stub("node", 'test "$1" = qualification/resources/reuse/fixtures.mjs\n')
        stub("bun", """
test "$1" = build
out=${3%/*}
name=${out#target/orca-}
if [ "$name" = extent ] && [ "${CHANGE-}" = bad-control ]; then name=other; fi
if [ "$name" = sections ]; then grep -Fq 'from "./sections";' "$3"; fi
if [ "$name" = sections ] && [ "${CHANGE-}" = worker ]; then name=other; fi
touch "$out/consumer.js"
printf '%s' "$name" > "$out/test.worker.js"
""")
        stub("docker", """
case "$1" in
    info) echo arm64; exit ;;
    buildx) test "$2" = build ;;
    run)
        for arg in "$@"; do
            case "$arg" in
                */web:/project/target/orca-adapter:ro)
                    cat "${arg%%:*}/consumer.js" > launched
                    exit 18 ;;
            esac
        done
        exit 19 ;;
    *) exit 20 ;;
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
    printf loader > "$out/plate.mjs"
    case "${CHANGE-}" in
        bad-catalog) printf drift > "$out/catalog.json" ;;
        same-wasm) name=compact ;;
        loader) printf drift > "$out/plate.mjs" ;;
        wasm) name=other ;;
    esac
fi
printf '%s' "$name" > "$out/plate.wasm"
""")


class SectionEvidence(unittest.TestCase):
    def test_lineage_and_recipe(self):
        pins = artifacts.reviewed("sections")
        recipe = evidence.build_inputs({}, "sections", pins)
        self.assertTrue({"compact", "extent", "sections"} <= recipe.keys())
        self.assertEqual(
            set(recipe["sections"]),
            {str(ADAPTER / file) for file in (
                "extent.sha256", "sections.ts", "sections/Dockerfile",
                "sections/cache.hpp", "sections/sections.patch",
            )},
        )
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for name in ("artifacts.sha256", "compact.sha256", "extent.sha256"):
            shutil.copyfile(ADAPTER / name, root / name)
        self.enterContext(patch.object(artifacts, "HERE", root))
        for variant in ("segmented", "compact", "extent"):
            control = artifacts.reviewed(variant)
            for file in pins:
                changed = "0" * 64 if file == "catalog.json" else control[file]
                lock = {**pins, file: changed}
                (root / "sections.sha256").write_text(
                    "".join(f"{digest}  {f}\n" for f, digest in lock.items())
                )
                with self.subTest(file=file, variant=variant), self.assertRaises(ValueError):
                    artifacts.reviewed("sections")

    def test_missing_impossible_and_nonrepeatable_counts(self):
        counts = {"calls": 12591, "checks": 20, "hits": 12000}
        rows = {key: {"evidence": {"sections": counts}} for key in ("first", "repeat")}
        self.assertEqual(capacity.check_sections(rows, 700), {**counts, "generations": 591})
        for change in (
            {"calls": 12590}, {"calls": 12592}, {"hits": -1}, {"hits": 0},
            {"checks": 0}, {"checks": True}, {"hits": 12000.0}, {"checks": 296},
            {"hits": 11999}, {"checks": 21}, {"extra": 1},
        ):
            other = {"evidence": {"sections": {**counts, **change}}}
            with self.subTest(change=change), self.assertRaises(ValueError):
                capacity.check_sections({**rows, "repeat": other}, 700)
        with self.assertRaises(ValueError):
            capacity.read_section_counts({})
        with self.assertRaisesRegex(ValueError, "release comparison"):
            evidence.main("sections", "missing.json")

    def test_matching_but_impossible_section_work(self):
        for calls, checks, hits in (
            (12590, 18, 100), (12591, 0, 1), (12591, 18, 0), (12591, 18, 12556),
        ):
            counters = {"calls": calls, "checks": checks, "hits": hits}
            row = {"evidence": {"sections": counters}}
            with self.subTest(counts=counters), self.assertRaises(ValueError):
                capacity.check_sections({"first": row, "repeat": row}, 700)

    def test_wide_export_refusals_still_require_the_same_perimeter_work(self):
        counts = {"calls": 81, "checks": 18, "hits": 18}
        rows = {
            key: {"evidence": {"sections": counts.copy()}}
            for key in ("first", "repeat", "standard")
        }
        rows["boundaries"] = {
            key: {"sections": counts.copy()} for key in ("output", "scratch")
        }
        self.assertEqual(capacity.check_sections(rows, 5)["generations"], 63)
        for key in ("standard", "output", "scratch"):
            changed = deepcopy(rows)
            row = changed[key]["evidence"] if key == "standard" else changed["boundaries"][key]
            row["sections"]["hits"] -= 1
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "across retries"):
                capacity.check_sections(changed, 5)
