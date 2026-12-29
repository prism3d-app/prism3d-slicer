import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tools.ci import orca_offer as offer


class FrozenRecipe(unittest.TestCase):
    def test_all_downloads_become_verified_local_inputs(self):
        files, pins = offer.inventory()
        recipe = files["engines/orca/Dockerfile.local"].decode()
        self.assertNotIn("\nADD ", recipe)
        self.assertTrue(
            all(
                line.startswith("RUN --network=none ")
                for line in recipe.splitlines()
                if line.startswith("RUN ")
            )
        )
        archives = [name for name in pins if name.startswith("engines/orca/archives/")]
        self.assertEqual(len(archives), 14)
        for path in archives:
            name = Path(path).name
            self.assertIn(f"COPY archives/{name} ", recipe)
            self.assertIn(f"echo '{pins[path]}  {name}' | sha256sum -c -", recipe)
        for port in ("zlib", "libpng"):
            self.assertIn(f"> {port}/.emscripten_url", recipe)
        self.assertEqual(
            recipe.partition("FROM deps AS configured")[2],
            files["engines/orca/Dockerfile"]
            .decode()
            .partition("FROM deps AS configured")[2],
        )
        for name in (
            "work/NOTICE",
            "work/orca/LICENSE.txt",
            "emsdk/upstream/emscripten/LICENSE",
            "usr/share/common-licenses/LGPL-2.1",
            "work/deps-src/libnoise-1.0/src/noise.h",
            "work/deps-src/nlopt-2.5.0/src/algs/luksan/COPYRIGHT",
            "work/orca/deps_src/libnest2d/tools/benchmark.h",
            "work/orca/deps_src/mcut/include/mcut/internal/cdt/LICENSE.txt",
        ):
            self.assertIn(f"notices/{name}", pins)
        self.assertEqual(pins[f"runtime/{offer.RUNTIME}"], offer.RUNTIME_SHA256)
        for script in ("stage.sh", "run.sh", "Dockerfile", "Dockerfile.append"):
            self.assertIn(f"tools/ci/orca_relink/{script}", files)
        self.assertEqual(pins, offer.inventory()[1])

    def test_notice_inventory_rejects_ambiguous_or_outside_paths(self):
        entry = "a" * 64 + "  work/source/LICENSE"
        for invalid in (
            entry + "\n" + entry,
            entry.replace("source/", "../"),
            entry.replace("work/", "/work/"),
            entry.replace("work/source/LICENSE", "work/LICENSE"),
            "short  work/source/LICENSE",
        ):
            with (
                self.subTest(invalid=invalid),
                patch.object(offer.subprocess, "check_output", return_value=invalid),
                self.assertRaisesRegex(ValueError, "notice"),
            ):
                offer.notices()

    def test_reject_unreviewed_download(self):
        recipe = offer.local_files()["engines/orca/Dockerfile"].decode()
        with self.assertRaisesRegex(ValueError, "acquisition"):
            offer.replay(recipe.replace("ADD --checksum=", "ADD ", 1))


class CheckBundle(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.pins = {}
        for name in ("archive", "Dockerfile.local", "notices/LICENSE", "SHA256SUMS"):
            path = self.root / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(name.encode())
            self.pins[name] = hashlib.sha256(name.encode()).hexdigest()

    def test_check_against_external_pins_and_retry(self):
        for name in self.pins:
            path = self.root / name
            path.write_bytes(b"replacement")
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "drift"):
                offer.check(self.root, self.pins)
            path.write_bytes(name.encode())
        offer.check(self.root, self.pins)

    def test_missing_extra_and_linked_files_fail_closed(self):
        extra = self.root / ".dockerignore"
        extra.touch()
        with self.assertRaisesRegex(ValueError, "Unexpected file"):
            offer.check(self.root, self.pins)
        extra.unlink()
        archive = self.root / "archive"
        archive.unlink()
        with self.assertRaisesRegex(ValueError, "Missing"):
            offer.check(self.root, self.pins)
        archive.symlink_to("SHA256SUMS")
        with self.assertRaisesRegex(ValueError, "Unexpected link"):
            offer.check(self.root, self.pins)

    def test_directory_link_cannot_redirect_offer_verification(self):
        alias = Path(self.enterContext(TemporaryDirectory())) / "alias"
        alias.symlink_to(self.root, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "offer directory"):
            offer.check(alias, self.pins)
