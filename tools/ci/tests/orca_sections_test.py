import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
ADAPTER = Path("engines/orca-adapter")
amd64 = import_module("engines.orca-adapter.amd64")
artifacts = import_module("engines.orca-adapter.artifacts")
capacity = import_module("engines.orca-adapter.capacity")
evidence = import_module("engines.orca-adapter.evidence")
reference = import_module("engines.orca-adapter.reference_build")


class AdapterBuild(unittest.TestCase):
    AMD64 = {"RUNNER_ARCH": "X64", "HOST_MACHINE": "Linux x86_64", "DAEMON": "linux/amd64"}

    @staticmethod
    def environment(root, **changes):
        return {
            **os.environ, "PATH": f"{root}:{os.environ['PATH']}",
            "GITHUB_ACTIONS": "true", "RUNNER_OS": "Linux", "RUNNER_ARCH": "ARM64",
            "HOST_MACHINE": "Linux aarch64", "DAEMON": "linux/arm64", "CHANGE": "",
            **changes,
        }

    def test_amd64_flag_only_accepts_a_native_short_replay(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.stage(root)
        env = self.environment(root, **self.AMD64)
        command = ["sh", ADAPTER / "verify.sh"]
        for arg in ("--capacity", "APP", "--reference", "--compact", "--extent", "--sections", "--amd64"):
            for args in (["--amd64", arg], [arg, "--amd64"]):
                with self.subTest(args=args):
                    run = subprocess.run([*command, *args], cwd=root, env=env, capture_output=True)
                    self.assertEqual(run.returncode, 2, run.stderr)
                    self.assertIn(b"Usage:", run.stderr)
        for changed in (
            {"RUNNER_ARCH": "ARM64"}, {"RUNNER_ARCH": ""}, {"RUNNER_OS": "Windows"},
            {"HOST_MACHINE": "Linux aarch64"}, {"HOST_MACHINE": "Darwin x86_64"},
            {"DAEMON": "linux/arm64"}, {"DAEMON": "windows/amd64"},
        ):
            with self.subTest(changed=changed):
                run = subprocess.run(
                    [*command, "--amd64"], cwd=root, env={**env, **changed}, capture_output=True
                )
                self.assertEqual(run.returncode, 2, run.stderr)

    def test_staged_compilers_reject_drift_before_build(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.stage(root)
        command = ["sh", ADAPTER / "verify.sh"]
        source = root / "engines/orca/Dockerfile"
        source.write_text(source.read_text().replace(amd64.ARM64, "drift"))
        for args, changes in ((["--amd64"], self.AMD64), (["--sdk-full", "arm64"], {})):
            run = subprocess.run(
                [*command, *args], cwd=root, env=self.environment(root, **changes), capture_output=True
            )
            self.assertIn(b"Unexpected build input digest", run.stderr)
        self.assertFalse((root / "built").exists())
        self.assertFalse((root / "launched").exists())

    def test_both_hosts_must_match_all_four_pins_before_launch(self):
        for platform, args, changes in (
            ("linux/amd64", ["--amd64"], self.AMD64),
            ("linux/arm64", [], {}),
        ):
            with self.subTest(platform=platform):
                root = Path(self.enterContext(tempfile.TemporaryDirectory()))
                self.stage(root)
                env = self.environment(root, **changes)
                command = ["sh", ADAPTER / "verify.sh", *args]
                self.check_drift(root, env, command)
                run = subprocess.run(command, cwd=root, env=env, capture_output=True)
                self.assertEqual(run.returncode, 18, run.stderr)
                self.assertEqual((root / "launched").read_text(), "packed-client")
                self.assertIn(f"--platform {platform} --target plate-artifacts", (root / "built").read_text())
                browser = (root / "browser").read_text()
                self.assertIn(f"--platform {platform} --rm --pull never --network none", browser)
                self.assertIn("--memory=4g --memory-swap=4g --cpus=2 --pids-limit=256", browser)
                self.assertIn(f"timeout 240 node {ADAPTER}/browser.mjs  {platform}", browser)
                self.check_staging(root, platform)

    def test_full_sdk_replay_is_native_and_isolates_both_drivers_from_the_browser(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.stage(root)
        command = ["sh", ADAPTER / "verify.sh", "--sdk-full"]
        for args in ([], ["APP"], ["amd64", "APP"], ["arm64", "--capacity"], ["amd64"]):
            run = subprocess.run([*command, *args], cwd=root, env=self.environment(root), capture_output=True)
            self.assertEqual(run.returncode, 2, run.stderr)
        self.assertFalse((root / "built").exists())
        self.stub_drivers(root)
        self.check_full_launch(root, command)

    @staticmethod
    def stub_drivers(root):
        (root / "python3").write_text("""#!/bin/sh
set -eu
case "$3" in
    engines.orca-adapter.reference_check|engines.orca-adapter.portable_replay)
        test "$4" = stage && test "linux/$6" = "$DAEMON"
        echo "$3" >> drivers
        touch "$5/Dockerfile"
        exit ;;
esac
exec "$PYTHON" "$@"
""")
        (root / "python3").chmod(0o755)

    def check_full_launch(self, root, command):
        for arch, changes in (("arm64", {}), ("amd64", self.AMD64)):
            env = self.environment(root, PYTHON=sys.executable, **changes)
            run = subprocess.run([*command, arch], cwd=root, env=env, capture_output=True)
            self.assertEqual(run.returncode, 18, run.stderr)
            self.check_shared_stages(root, arch, "adapter")
            self.assertEqual((root / "drivers").read_text().splitlines(), [
                "engines.orca-adapter.reference_check", "engines.orca-adapter.portable_replay",
            ])
            (root / "drivers").unlink()
            self.assertIn("--target plate-results --no-cache-filter plate-check", (root / "built").read_text())
            self.assertEqual((root / "launched").read_text(), "packed-client")
            browser = (root / "browser").read_text()
            self.assertIn(f"--platform linux/{arch} --rm --pull never --network none", browser)
            self.assertIn("--memory=5g --memory-swap=5g", browser)
            self.assertIn(f"timeout 2100 node {ADAPTER}/browser.mjs --capacity linux/{arch}", browser)
            self.assertNotIn("/result", browser)

    def test_paired_sdk_checks_both_workers_before_launch_and_propagates_failure(self):
        for arch, changes in (("arm64", {}), ("amd64", self.AMD64)):
            root = Path(self.enterContext(tempfile.TemporaryDirectory()))
            self.stage(root)
            self.stub_drivers(root)
            env = self.environment(root, PYTHON=sys.executable, PAIRED="1", **changes)
            command = ["sh", ADAPTER / "verify.sh", "--sdk-sections", arch]
            (root / ADAPTER / "sections.sha256").write_text(self.digests("sections", "sections", "loader"))
            stale = root / "target/orca-sections/plate.wasm"
            stale.parent.mkdir(parents=True)
            stale.write_text("sections")
            for change in ("partial", "plate.wasm", "bad-control", "worker", "wasm"):
                run = subprocess.run(command, cwd=root, env={**env, "CHANGE": change}, capture_output=True)
                self.assertNotEqual(run.returncode, 0)
                self.assertFalse((root / "workers").exists())
            run = subprocess.run(command, cwd=root, env=env, capture_output=True)
            self.assertEqual(run.returncode, 18, run.stderr)
            self.assertEqual((root / "workers").read_text().splitlines(), ["artifacts", "sections"])
            self.check_shared_stages(root, arch, "adapter", "compact", "sections")
            self.assertEqual((root / "drivers").read_text().splitlines(), [
                "engines.orca-adapter.reference_check", "engines.orca-adapter.portable_replay",
            ])
            self.assertIn(f"--capacity linux/{arch} --scratch-probe", (root / "browser").read_text())

    def test_envelope_runs_only_the_locked_sections_worker_and_both_native_drivers(self):
        for arch, changes in (("arm64", {}), ("amd64", self.AMD64)):
            root = Path(self.enterContext(tempfile.TemporaryDirectory()))
            self.stage(root)
            self.stub_drivers(root)
            env = self.environment(root, PYTHON=sys.executable, PAIRED="1", **changes)
            command = ["sh", ADAPTER / "verify.sh", "--sdk-envelope", arch]
            extra = subprocess.run([*command, "APP"], cwd=root, env=env, capture_output=True)
            self.assertEqual(extra.returncode, 2)
            missing = subprocess.run(command, cwd=root, env=env, capture_output=True)
            self.assertIn(b"missing reviewed adapter lock", missing.stderr)
            self.assertFalse((root / "built").exists())
            (root / ADAPTER / "sections.sha256").write_text(self.digests("sections", "sections", "loader"))
            run = subprocess.run(command, cwd=root, env=env, capture_output=True)
            self.assertEqual(run.returncode, 18, run.stderr)
            self.assertEqual((root / "workers").read_text().splitlines(), ["sections"])
            self.check_shared_stages(root, arch, "compact", "sections")
            self.assertEqual((root / "drivers").read_text().splitlines(), [
                "engines.orca-adapter.reference_check", "engines.orca-adapter.portable_replay",
            ])
            browser = (root / "browser").read_text()
            self.assertIn("--memory=3g --memory-swap=3g", browser)
            self.assertIn(f"--envelope linux/{arch}", browser)
            self.assertNotIn("--scratch-probe", browser)

    def test_motion_requires_both_builds_in_the_same_amd64_run(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.stage(root)
        command = ["sh", ADAPTER / "verify.sh", "--motion-amd64"]
        for arg in ("--amd64", "APP", "--capacity"):
            run = subprocess.run([*command, arg], cwd=root, capture_output=True)
            self.assertEqual(run.returncode, 2)
        env = self.environment(root, **self.AMD64)
        self.check_drift(root, env, command)
        # Mock the native build, not the launcher's control flow.
        (root / "python3").write_text("""#!/bin/sh
set -eu
if [ "$3" = engines.orca-adapter.reference_check ]; then
    test "$4" = stage && test "$6" = amd64
    touch "$5/Dockerfile"
    exit
fi
exec "$PYTHON" "$@"
""")
        (root / "python3").chmod(0o755)
        env["PYTHON"] = sys.executable
        run = subprocess.run(command, cwd=root, env=env, capture_output=True)
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("--target plate-results --no-cache-filter plate-check", (root / "built").read_text())
        self.assertFalse((root / "launched").exists())
        run = subprocess.run(command, cwd=root, env={**env, "MOTION": "1"}, capture_output=True)
        self.assertEqual(run.returncode, 18, run.stderr)
        browser = (root / "browser").read_text()
        self.assertIn("--platform linux/amd64 --rm --pull never --network none --read-only", browser)
        self.assertIn("timeout 1200 node engines/orca-adapter/browser.mjs --motion linux/amd64", browser)

    def check_drift(self, root, env, command):
        lock = root / ADAPTER / "artifacts.sha256"
        expected = lock.read_text()
        for name in artifacts.FILES:
            run = subprocess.run(command, cwd=root, env={**env, "CHANGE": name}, capture_output=True)
            self.assertNotEqual(run.returncode, 0)
            self.assertIn(f"{name}: FAILED".encode(), run.stderr)
            for file in artifacts.FILES:
                data = (root / "target/orca-adapter" / file).read_bytes()
                self.assertIn(f"{hashlib.sha256(data).hexdigest()}  {file}".encode(), run.stderr)
            self.assertEqual(lock.read_text(), expected)
            self.assertFalse((root / "launched").exists())

    def check_staging(self, root, platform):
        frozen = (ROOT / "engines/orca/Dockerfile").read_text()
        self.assertEqual((root / "engines/orca/Dockerfile").read_text(), frozen)
        if platform == "linux/amd64":
            frozen = frozen.replace(
                f"{amd64.ARM64} AS deps\n",
                f"{amd64.AMD64} AS deps\nARG BUILDPLATFORM\n"
                'RUN --network=none test "$BUILDPLATFORM" = linux/amd64\n',
            )
        self.assertTrue((root / "staged-adapter").read_text().startswith(frozen))

    def check_shared_stages(self, root, arch, *variants):
        platform = f"linux/{arch}"
        machine, image, _ = reference.TARGETS[platform]
        prefix, _ = reference.core(platform, machine).split("FROM smoke AS native-deps")
        self.assertIn(f"FROM emscripten/emsdk@sha256:{image} AS deps", prefix)
        self.assertIn(f'test "$BUILDPLATFORM" = {platform}', prefix)
        for name in variants:
            self.assertTrue((root / f"staged-{name}").read_text().startswith(prefix), name)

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
            env = self.environment(root)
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
            env = self.environment(root)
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
            frozen = (ROOT / "engines/orca/Dockerfile").read_text()
            for name in ("compact", "sections"):
                self.assertTrue((root / f"staged-{name}").read_text().startswith(frozen))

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
            "engines/orca/inputs.py",
            "tools/ci/native-platform.sh",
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

        stub("uname", 'test "$1" = -sm\necho "$HOST_MACHINE"\n')
        stub("bunx", 'test "$1" = tsc\n')
        (root / "tools/ci/build-sdk-consumer.sh").write_text(
            "set -eu\nmkdir -p target/sdk-browser/orca\n"
            "printf packed-client > target/sdk-browser/orca/consumer.js\n"
        )
        stub("node", 'test "$1" = qualification/resources/reuse/fixtures.mjs\n')
        stub("bun", """
test "$1" = build
out=$7
name=${out#target/orca-}
if [ "$name" = adapter ]; then
    name=artifacts
    if [ "$CHANGE" = test.worker.js ]; then name=other; fi
fi
if [ "$name" = extent ] && [ "${CHANGE-}" = bad-control ]; then name=other; fi
if [ "$name" = sections ]; then grep -Fq 'from "./sections";' "$3"; fi
if [ "$name" = sections ] && [ "${CHANGE-}" = worker ]; then name=other; fi
touch "$out/consumer.js"
printf '%s' "$name" > "$out/test.worker.js"
""")
        stub("docker", """
case "$1" in
    info) echo "$DAEMON"; exit ;;
    buildx) test "$2" = build; echo "$*" > built ;;
    run)
        echo "$*" > browser
        for arg in "$@"; do
            case "$arg" in
                *:/project/target/orca-adapter:ro)
                    cat "${arg%%:*}/consumer.js" > launched
                    if [ "${PAIRED-}" = 1 ]; then
                        test "$(cat launched)" = packed-client
                        worker=$(cat "${arg%%:*}/test.worker.js")
                        echo "$worker" >> workers
                        test "$worker" != artifacts || exit 0
                    fi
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
if [ "${MOTION-}" = 1 ] && [ "$out" != target/orca-adapter ]; then
    touch "$out/pair.gcode" "$out/nine.gcode"
    exit
fi
name=${out#target/orca-}
case "$name" in adapter|compact|sections) cp "$recipe" "staged-$name" ;; esac
printf catalog > "$out/catalog.json"
printf glue > "$out/plate.mjs"
if [ "$name" = adapter ]; then
    name=old
    case "$CHANGE" in
        catalog.json|plate.mjs) printf drift > "$out/$CHANGE" ;;
        plate.wasm) name=other ;;
    esac
fi
if [ "$name" = sections ]; then
    grep -Fq 'FROM compact-plate AS sections-plate' "$recipe"
    printf loader > "$out/plate.mjs"
    case "${CHANGE-}" in
        partial) exit 0 ;;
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
            evidence.main("sections", "missing.json", "linux/arm64")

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
