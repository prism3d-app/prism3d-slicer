import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from engines.orca.native import verify as native


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class NativeEvidence(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(TemporaryDirectory()))
        (self.root / "native.sha256").write_bytes(native.REFERENCE.read_bytes())
        meshes = {"original": b"box", "moved": b"translated box"}
        commands = {"original": b"G1 X33", "moved": b"G1 X63"}
        for name, mesh in meshes.items():
            (self.root / f"{name}.stl").write_bytes(mesh)
            (self.root / f"{name}.json").write_bytes(b"{}")
            (self.root / f"{name}.gcode").write_bytes(
                b"; timestamp\n  PRINT_START  \n" + commands[name] + b" ; travel\n"
                b"; CONFIG_BLOCK_START\n; bed = PEI\n; CONFIG_BLOCK_END\n"
            )
        self.enterContext(
            patch.multiple(
                native,
                MESHES={key: digest(data) for key, data in meshes.items()},
                COMMANDS={key: digest(b"PRINT_START\n" + move) for key, move in commands.items()},
                EFFECTIVE=digest(b"; bed = PEI"),
                SETTINGS=digest(b"{}"),
            )
        )

    def test_timestamp_changes_but_commands_and_effective_settings_are_pinned(self) -> None:
        path = self.root / "original.gcode"
        data = path.read_bytes()
        path.write_bytes(data.replace(b"timestamp", b"new timestamp"))
        native.verify(self.root)
        for changed, field in [
            (data.replace(b"PEI", b"cool"), "config"),
            (data.replace(b"PRINT_START", b"PRINT_START\nM112"), "commands"),
            ((self.root / "moved.gcode").read_bytes(), "commands"),
        ]:
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, f"original {field}"):
                path.write_bytes(changed)
                native.verify(self.root)

    def test_requires_both_placements_and_their_build_inputs(self) -> None:
        for name in ("native.sha256", "original.stl", "moved.json"):
            path = self.root / name
            original = path.read_bytes()
            path.write_bytes(original + b"drift")
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "Unexpected native"):
                native.verify(self.root)
            path.write_bytes(original)
        (self.root / "moved.gcode").unlink()
        with self.assertRaises(FileNotFoundError):
            native.verify(self.root)
