import hashlib
import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tools.ci.orca_cli import compare


class ResolvedSettings(unittest.TestCase):
    def test_no_coercion_or_unordered_vectors(self):
        native = {"same": ["1"], "old": "", "a": "0.2", "b": "1", "c": ["2", "1"]}
        cli = {"c": ["1", "2"], "a": "0.20", "new": [], "b": ["1"], "same": ["1"]}
        self.assertEqual(
            compare.compare(native, cli),
            {
                "equal": 1,
                "nativeOnly": ["old"],
                "cliOnly": ["new"],
                "changed": {
                    "a": {"native": "0.2", "cli": "0.20"},
                    "b": {"native": "1", "cli": ["1"]},
                    "c": {"native": ["2", "1"], "cli": ["1", "2"]},
                },
            },
        )

    def test_raw_pins_guard_both_inputs_before_reporting_values(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        native, cli = root / "original.json", root / "u1.json"
        native.write_bytes(b'{"bed":"PEI"}')
        cli.write_bytes(b'{"bed":"Cool"}')
        native_pin = hashlib.sha256(native.read_bytes()).hexdigest()
        cli_pin = hashlib.sha256(cli.read_bytes()).hexdigest()
        self.enterContext(patch.object(compare.verify, "SETTINGS", native_pin))
        self.enterContext(patch.object(compare, "CLI", cli_pin))
        self.enterContext(patch("sys.argv", ["compare", str(native), str(cli)]))
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(compare.main(), 1)
        self.assertEqual(json.loads(out.getvalue())["changed"]["bed"]["cli"], "Cool")

        for path in (native, cli):
            original = path.read_bytes()
            for bad in (
                original + b"\n",
                b"{" * (compare.LIMIT + 1),
                b'{"unexpected":"value"}',
            ):
                path.write_bytes(bad)
                with (
                    self.subTest(path=path, size=len(bad)),
                    redirect_stdout(io.StringIO()) as out,
                    redirect_stderr(io.StringIO()),
                ):
                    self.assertEqual(compare.main(), 2)
                    self.assertEqual(out.getvalue(), "")
            path.write_bytes(original)

        cli.write_bytes(native.read_bytes())
        with redirect_stderr(io.StringIO()):
            self.assertEqual(compare.main(), 2)
        with patch.object(compare, "CLI", native_pin), redirect_stdout(io.StringIO()):
            self.assertEqual(compare.main(), 0)
