import subprocess
import unittest
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory

from tools.ci.orca_gate import engines, select, verify


def git(*args: str) -> str:
    identity = ["-c", "user.name=Test", "-c", "user.email=test@example.com"]
    command = ["git", *identity, *args]
    return subprocess.check_output(command, text=True).strip()


def commit(*paths: str) -> str:
    for name in paths:
        path = Path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(name)
    git("add", "-A")
    git("commit", "--no-gpg-sign", "-qm", "fixture")
    return git("rev-parse", "HEAD")


class ProofSelection(unittest.TestCase):
    def setUp(self) -> None:
        repo = self.enterContext(TemporaryDirectory())
        self.enterContext(chdir(repo))
        git("init", "-q")
        self.base = commit("engines/orca/Dockerfile")

    def test_verifier_inputs_and_gate_changes(self) -> None:
        for path in (
            "engines/orca/tbb/header.h",
            "tools/ci/verify-orca.sh",
            "tools/ci/tests/orca_build_inputs_test.py",
            "tools/ci/tests/orca_u1_inputs_test.py",
            ".github/workflows/ci.yml",
            "tools/ci/orca_gate.py",
            "tools/ci/tests/orca_gate_test.py",
        ):
            with self.subTest(path=path):
                base = git("rev-parse", "HEAD")
                self.assertEqual(select("pull_request", base, commit(path)), "run")

    def test_rename_out_then_in_and_delete(self) -> None:
        source = Path("engines/orca/Dockerfile")
        moved = source.rename("unrelated\nname")
        outside = commit()
        moved.rename(source)
        inside = commit()
        source.unlink()
        deleted = commit()
        self.assertEqual(select("pull_request", self.base, outside), "run")
        self.assertEqual(select("pull_request", outside, inside), "run")
        self.assertEqual(select("pull_request", inside, deleted), "run")

    def test_change_after_first_300_files(self) -> None:
        files = [f"docs/file{i}" for i in range(301)]
        head = commit(*files, "engines/orca/smoke.sha256")
        self.assertEqual(select("pull_request", self.base, head), "run")

    def test_only_the_pr_side_since_the_merge_base_counts(self) -> None:
        head = commit("packages/sdk/client.ts", "engines/orca-fork/port.cpp")
        git("checkout", "-q", self.base)
        base = commit("engines/orca/browser.sha256")
        commit("engines/orca/fine.patch")  # Neither event revision is HEAD.
        self.assertEqual(select("pull_request", base, head), "skip")
        self.assertEqual(select("pull_request", head, base), "run")
        self.assertEqual(select("push", base, head), "run")

    def test_missing_invalid_or_unknown_revision(self) -> None:
        for revision in ("", "HEAD", "f" * 40):
            with self.subTest(revision=revision):
                self.assertEqual(select("pull_request", self.base, revision), "run")
                self.assertEqual(select("pull_request", revision, self.base), "run")
                self.assertEqual(engines(revision, self.base), ["orca-sdk", "prusa-stock"])

    def test_native_replays_follow_engine_inputs_not_documentation(self):
        for path, expected in (
            ("engines/orca-adapter/consumer.ts", ["orca-sdk"]),
            ("tools/ci/build-orca-handoff.sh", ["orca-sdk"]),
            ("engines/orca-adapter/upstream.sha256", ["orca-sdk"]),
            ("engines/orca/inputs.py", ["orca-sdk"]),
            ("qualification/resources/fixtures.mjs", ["orca-sdk"]),
            ("qualification/snapmaker/capture.py", []),
            ("tools/ci/orca_cli/candidate/initialize.patch", ["orca-sdk"]),
            ("tools/ci/kernel-inputs.sha256", ["orca-sdk", "prusa-stock"]),
            ("tools/ci/compare_orca_u1.py", ["orca-sdk"]),
            ("packages/sdk/index.ts", ["orca-sdk"]),
            ("engines/prusaslicer/verify.sh", ["prusa-stock"]),
            ("families/slic3r/adapter.hpp", ["orca-sdk", "prusa-stock"]),
            ("engines/prusaslicer/README.md", []),
            ("engines/bambu-studio/consumer.ts", []),
        ):
            with self.subTest(path=path):
                base = git("rev-parse", "HEAD")
                self.assertEqual(engines(base, commit(path)), expected)

    def test_moving_an_input_between_engines_checks_both(self):
        Path("engines/prusaslicer").mkdir()
        Path("engines/orca/Dockerfile").rename("engines/prusaslicer/Dockerfile")
        both = ["orca-sdk", "prusa-stock"]
        self.assertEqual(engines(self.base, commit()), both)

    def test_multiple_merge_bases_do_not_authorize_a_skip(self) -> None:
        left = commit("left")
        git("checkout", "-q", self.base)
        right = commit("right")
        merge = ("commit-tree", "HEAD^{tree}", "-m", "merge", "-p")
        base = git(*merge, left, "-p", right)
        head = git(*merge, right, "-p", left)
        self.assertEqual(select("pull_request", base, head), "run")


class RequiredResults(unittest.TestCase):
    def setUp(self) -> None:
        jobs = ("attribution", "semgrep", "sdk", "adapter", "orca", "plan", "native")
        self.needs = {job: {"result": "success"} for job in jobs}
        self.needs["plan"]["outputs"] = {"proof": "run", "engines": '["orca-sdk"]'}

    def test_native_gate_requires_a_complete_known_selection(self):
        self.needs["native"]["result"] = "skipped"
        for value in (None, "", "unknown", '["unknown"]', '["orca-sdk"]', '["prusa-stock"]'):
            self.needs["plan"]["outputs"]["engines"] = value
            with self.subTest(value=value), self.assertRaises(SystemExit):
                verify("pull_request", self.needs)
        self.needs["native"]["result"] = "success"
        for value in ('["unknown"]', '["orca-sdk","orca-sdk"]', "null", "{}"):
            self.needs["plan"]["outputs"]["engines"] = value
            with self.subTest(value=value), self.assertRaises(SystemExit):
                verify("pull_request", self.needs)
        self.needs["native"]["result"] = "skipped"
        self.needs["plan"]["outputs"]["engines"] = "[]"
        verify("pull_request", self.needs)
        self.needs["native"]["result"] = "failure"
        with self.assertRaises(SystemExit):
            verify("pull_request", self.needs)

    def test_every_required_result_must_be_present_and_successful(self) -> None:
        verify("pull_request", self.needs)
        for job in self.needs:
            missing = self.needs.copy()
            del missing[job]
            with self.subTest(job=job), self.assertRaises(SystemExit):
                verify("pull_request", missing)
            for result in ("failure", "cancelled", "skipped", ""):
                changed = {**self.needs[job], "result": result}
                with (
                    self.subTest(job=job, result=result),
                    self.assertRaises(SystemExit),
                ):
                    verify("pull_request", {**self.needs, job: changed})

    def test_only_a_successful_explicit_pr_skip_is_valid(self) -> None:
        self.needs["orca"]["result"] = "skipped"
        for proof in (None, "", "unknown"):
            self.needs["plan"]["outputs"]["proof"] = proof
            with self.assertRaises(SystemExit):
                verify("pull_request", self.needs)
        self.needs["plan"]["outputs"]["proof"] = "skip"
        verify("pull_request", self.needs)
        self.needs["plan"]["result"] = "failure"
        with self.assertRaises(SystemExit):
            verify("pull_request", self.needs)

    def test_frozen_proof_cannot_skip_on_push(self) -> None:
        self.needs["attribution"]["result"] = "skipped"
        verify("push", self.needs)
        self.needs["plan"]["outputs"]["proof"] = "skip"
        self.needs["orca"]["result"] = "skipped"
        with self.assertRaises(SystemExit):
            verify("push", self.needs)
