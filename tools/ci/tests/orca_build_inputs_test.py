import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from engines.orca import inputs


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class PortInventory(unittest.TestCase):
    def test_every_local_patch_is_reviewed_and_unchanged(self) -> None:
        root = Path(inputs.__file__).parent
        patches = {path.relative_to(root).as_posix() for path in root.rglob("*.patch")}
        self.assertEqual(patches, set(inputs.PATCHES))
        for name, (_, pin, _) in inputs.PATCHES.items():
            with self.subTest(name=name):
                self.assertEqual(digest((root / name).read_bytes()), pin)


class OfflineBuild(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(TemporaryDirectory()))
        # Keep the actual predecessors and record paths. Use small, independent
        # edits so Git alone would accept a reordered or mixed variant build.
        fixture = {}
        for name, (previous, _, records) in inputs.PATCHES.items():
            file = Path(name).stem
            (self.root / file).write_bytes(b"first\nold\nlast\n")
            data = (
                f"--- a/{file}\n+++ b/{file}\n@@ -1,3 +1,3 @@\n"
                " first\n-old\n+new\n last\n"
            ).encode()
            self.write(name, data)
            for path in records:
                self.write(path, path.encode())
            fixture[name] = (
                previous,
                digest(data),
                {path: digest(path.encode()) for path in records},
            )
        self.enterContext(patch.object(inputs, "PATCHES", fixture))

    def write(self, name: str, data: bytes) -> None:
        file = self.root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)

    def stock(self) -> None:
        for name in ("deps.patch", "core.patch", "u1.patch"):
            inputs.apply(self.root, name)
        self.assertEqual((self.root / "u1").read_bytes(), b"first\nnew\nlast\n")

    def test_fine_requires_stock_and_cannot_feed_native(self) -> None:
        with self.assertRaisesRegex(ValueError, "patch order"):
            inputs.apply(self.root, "core.patch")
        self.stock()
        inputs.apply(self.root, "fine.patch")
        with self.assertRaisesRegex(ValueError, "patch order"):
            inputs.apply(self.root, "native/dependencies.patch")
        self.assertIn(b"old", (self.root / "dependencies").read_bytes())

    def test_native_branches_from_stock_without_the_fine_override(self) -> None:
        self.stock()
        inputs.apply(self.root, "native/dependencies.patch")
        self.assertIn(b"new", (self.root / "dependencies").read_bytes())
        self.assertIn(b"old", (self.root / "fine").read_bytes())

    def test_missing_or_changed_records_stop_the_relevant_stage(self) -> None:
        (self.root / "NOTICE").unlink()
        with self.assertRaisesRegex(FileNotFoundError, "NOTICE"):
            inputs.apply(self.root, "deps.patch")
        self.write("NOTICE", b"NOTICE")
        inputs.apply(self.root, "deps.patch")
        for path in ("orca/LICENSE.txt", "orca/README.md", "orca/version.inc"):
            self.write(path, b"replacement")
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, path):
                inputs.apply(self.root, "core.patch")
            self.write(path, path.encode())
        inputs.apply(self.root, "core.patch")

    def test_changed_patch_bytes_are_rejected_even_if_applicable(self) -> None:
        file = self.root / "deps.patch"
        original = file.read_bytes()
        file.write_bytes(original.replace(b"+new", b"+other"))
        with self.assertRaisesRegex(ValueError, "digest: .*deps.patch"):
            inputs.apply(self.root, "deps.patch")
        self.assertIn(b"old", (self.root / "deps").read_bytes())

    def test_no_fuzz_or_offset_and_retry_after_repair(self) -> None:
        source = self.root / "deps"
        original = source.read_bytes()
        for data, error in (
            (original.replace(b"last", b"changed"), "does not apply"),
            (b"shifted\n" + original, "offset 1 line"),
        ):
            source.write_bytes(data)
            with self.subTest(data=data), self.assertRaisesRegex(ValueError, error):
                inputs.apply(self.root, "deps.patch")
            self.assertEqual(source.read_bytes(), data)
        source.write_bytes(original)
        inputs.apply(self.root, "deps.patch")
        self.assertIn(b"new", source.read_bytes())
